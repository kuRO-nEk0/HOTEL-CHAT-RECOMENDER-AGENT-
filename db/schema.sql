-- ============================================================
-- Chat-based hotel property recommender
-- Target: PostgreSQL 15+ / Supabase
--
-- Three-layer property model:
--   Layer 1  properties, room_types, availability   -> hard filters (SQL)
--   Layer 2  property_profiles                      -> soft match (pgvector)
--   Layer 3  property_signals                       -> reranking weights
-- ============================================================

create extension if not exists vector;      -- pgvector, semantic search
create extension if not exists postgis;     -- geo distance
create extension if not exists pg_trgm;     -- fuzzy locality / name matching

-- ------------------------------------------------------------
-- Controlled vocabularies
-- The slot extractor MUST emit values from these lists.
-- Free text here is what kills a recommender: "wifi" / "Wi-Fi"
-- / "internet" must all collapse to one token.
-- ------------------------------------------------------------

create type property_type as enum (
  'hotel', 'resort', 'homestay', 'guesthouse',
  'hostel', 'serviced_apartment', 'villa', 'lodge'
);

create table amenity_vocab (
  code        text primary key,          -- 'wifi', 'parking', 'pool'
  label       text not null,             -- 'Free WiFi'
  category    text not null,             -- 'connectivity','recreation','food',...
  is_filterable boolean not null default true
);

-- ------------------------------------------------------------
-- LAYER 1 — hard constraints
-- ------------------------------------------------------------

create table properties (
  id                  uuid primary key default gen_random_uuid(),
  external_id         text unique not null,        -- MyTravaly property code
  name                text not null,
  type                property_type not null,
  star_rating         smallint check (star_rating between 1 and 5),

  -- location
  country             text not null default 'IN',
  state               text not null,
  city                text not null,
  locality            text,                        -- 'Uzan Bazar', 'Paltan Bazar'
  address             text,
  geo                 geography(Point, 4326) not null,

  -- denormalised price envelope, refreshed nightly from availability.
  -- Used only to prune candidates cheaply; the real price comes from
  -- the availability table for the actual stay dates.
  min_price_inr       integer,
  max_price_inr       integer,

  total_rooms         smallint,
  check_in_time       time not null default '14:00',
  check_out_time      time not null default '11:00',

  -- policy flags. In the Indian market these are dealbreakers, not
  -- preferences, so they belong in the WHERE clause and never in the
  -- embedding.
  local_id_accepted        boolean not null default false,
  unmarried_couples_allowed boolean not null default false,
  pets_allowed             boolean not null default false,
  alcohol_permitted        boolean not null default true,
  veg_only_kitchen         boolean not null default false,
  wheelchair_accessible    boolean not null default false,

  amenities           text[] not null default '{}',  -- FK-by-convention to amenity_vocab.code

  is_active           boolean not null default true,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

create index properties_city_active_idx on properties (city, is_active) where is_active;
create index properties_geo_idx         on properties using gist (geo);
create index properties_amenities_idx   on properties using gin (amenities);
create index properties_price_idx       on properties (min_price_inr);
create index properties_locality_trgm   on properties using gin (locality gin_trgm_ops);

create table room_types (
  id              uuid primary key default gen_random_uuid(),
  property_id     uuid not null references properties(id) on delete cascade,
  name            text not null,                   -- 'Deluxe Double'
  base_occupancy  smallint not null default 2,
  max_occupancy   smallint not null default 3,
  extra_bed       boolean not null default false,
  bed_type        text,
  size_sqft       integer
);

create index room_types_property_idx on room_types (property_id);

-- Daily grain. This is the only source of truth for price and stock.
create table availability (
  room_type_id    uuid not null references room_types(id) on delete cascade,
  stay_date       date not null,
  rooms_available smallint not null default 0,
  rate_inr        integer not null,
  min_nights      smallint not null default 1,
  primary key (room_type_id, stay_date)
);

create index availability_date_idx on availability (stay_date) where rooms_available > 0;

-- ------------------------------------------------------------
-- LAYER 2 — semantic profile
--
-- One synthesised paragraph per property, generated OFFLINE from
-- description + amenities + review text, then embedded. This is what
-- matches "peaceful", "good for elderly parents", "walkable" — words
-- that will never be a column.
--
-- 384 dims = bge-small-en-v1.5 / all-MiniLM-L6-v2. Change if you swap
-- the encoder; the index has to be rebuilt when you do.
-- ------------------------------------------------------------

create table property_profiles (
  property_id   uuid primary key references properties(id) on delete cascade,
  blurb         text not null,
  embedding     vector(384) not null,
  source_hash   text not null,        -- hash of inputs; regenerate blurb when it changes
  generated_at  timestamptz not null default now()
);

create index property_profiles_embedding_idx
  on property_profiles using hnsw (embedding vector_cosine_ops);

-- ------------------------------------------------------------
-- LAYER 3 — derived signals, recomputed nightly
-- ------------------------------------------------------------

create table property_signals (
  property_id            uuid primary key references properties(id) on delete cascade,

  review_count           integer not null default 0,
  avg_rating             numeric(3,2),              -- 0.00 - 5.00

  -- aspect scores mined from review text; null when too few reviews
  score_cleanliness      numeric(3,2),
  score_staff            numeric(3,2),
  score_location         numeric(3,2),
  score_value            numeric(3,2),
  score_quietness        numeric(3,2),
  score_food             numeric(3,2),

  distance_airport_km    numeric(6,2),
  distance_railway_km    numeric(6,2),

  booking_conversion_rate numeric(5,4),             -- bookings / detail views
  cancellation_rate       numeric(5,4),
  popularity_score        numeric(5,4),             -- normalised 0-1

  computed_at            timestamptz not null default now()
);

create table landmarks (
  id        uuid primary key default gen_random_uuid(),
  name      text not null,
  city      text not null,
  category  text not null,        -- 'nature','religious','transport','business','shopping'
  geo       geography(Point, 4326) not null
);

create index landmarks_geo_idx  on landmarks using gist (geo);
create index landmarks_name_trgm on landmarks using gin (name gin_trgm_ops);

-- ------------------------------------------------------------
-- Conversation state
--
-- Slots are stored merged-to-date, so a turn only has to carry the
-- delta. chat_turns doubles as your training / eval log.
-- ------------------------------------------------------------

create table chat_sessions (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid,                                 -- null for anonymous
  created_at    timestamptz not null default now(),
  last_active_at timestamptz not null default now()
);

create table chat_slots (
  session_id          uuid primary key references chat_sessions(id) on delete cascade,
  city                text,
  locality            text,
  near_landmark       text,
  check_in            date,
  check_out           date,
  adults              smallint,
  children            smallint,
  rooms               smallint,
  budget_min_inr      integer,
  budget_max_inr      integer,
  budget_basis        text check (budget_basis in ('per_night','total')),
  property_types      property_type[] not null default '{}',
  required_amenities  text[] not null default '{}',
  policy_requirements text[] not null default '{}',
  vibe                text,                            -- free text -> embedded at query time
  rejected_property_ids uuid[] not null default '{}',
  updated_at          timestamptz not null default now()
);

create table chat_turns (
  id              bigserial primary key,
  session_id      uuid not null references chat_sessions(id) on delete cascade,
  role            text not null check (role in ('user','assistant')),
  content         text not null,
  extracted_slots jsonb,                               -- raw extractor output, for debugging
  shown_property_ids uuid[],                           -- what we recommended
  clicked_property_id uuid,                            -- implicit feedback
  latency_ms      integer,
  created_at      timestamptz not null default now()
);

create index chat_turns_session_idx on chat_turns (session_id, created_at);

-- ------------------------------------------------------------
-- Eval set. Twenty of these hand-written beats any amount of
-- "it feels good" in a review meeting.
-- ------------------------------------------------------------

create table eval_queries (
  id            serial primary key,
  query_text    text not null,
  expected_property_ids uuid[] not null,
  notes         text
);

-- ============================================================
-- Retrieval: hard filter + hybrid rerank in one round trip.
--
-- The LLM never sees this. It hands over a slot object; the app maps
-- that to these parameters and embeds `vibe` locally.
-- ============================================================

create or replace function search_properties(
  p_city              text,
  p_check_in          date,
  p_check_out         date,
  p_rooms             smallint     default 1,
  p_guests            smallint     default 2,
  p_budget_max_inr    integer      default null,
  p_budget_min_inr    integer      default null,
  p_required_amenities text[]      default '{}',
  p_property_types    property_type[] default '{}',
  p_needs_local_id    boolean      default false,
  p_needs_couple_friendly boolean  default false,
  p_needs_pets        boolean      default false,
  p_near_geo          geography    default null,
  p_radius_km         numeric      default null,
  p_query_embedding   vector(384)  default null,
  p_exclude_ids       uuid[]       default '{}',
  p_limit             integer      default 10
)
returns table (
  property_id     uuid,
  name            text,
  locality        text,
  nightly_rate    integer,
  total_price     integer,
  avg_rating      numeric,
  distance_km     numeric,
  semantic_score  numeric,
  final_score     numeric
)
language sql stable as $$
with nights as (
  select (p_check_out - p_check_in)::int as n
),
-- A property qualifies only if at least one room type has stock for
-- EVERY night of the stay. Counting dates is cheaper than a gaps check.
bookable as (
  select
    rt.property_id,
    min(sub.avg_rate)::int as nightly_rate
  from room_types rt
  join lateral (
    select avg(a.rate_inr) as avg_rate, count(*) as nights_covered
    from availability a
    where a.room_type_id = rt.id
      and a.stay_date >= p_check_in
      and a.stay_date <  p_check_out
      and a.rooms_available >= p_rooms
  ) sub on true
  cross join nights
  where sub.nights_covered = nights.n
    and rt.max_occupancy * p_rooms >= p_guests
  group by rt.property_id
),
candidates as (
  select
    p.id,
    p.name,
    p.locality,
    b.nightly_rate,
    (b.nightly_rate * (select n from nights))::int as total_price,
    s.avg_rating,
    s.popularity_score,
    case
      when p_near_geo is null then null
      else round((st_distance(p.geo, p_near_geo) / 1000)::numeric, 2)
    end as distance_km,
    case
      when p_query_embedding is null then 0.5
      else (1 - (pr.embedding <=> p_query_embedding))::numeric
    end as semantic_score
  from properties p
  join bookable b            on b.property_id = p.id
  left join property_signals s  on s.property_id = p.id
  left join property_profiles pr on pr.property_id = p.id
  where p.is_active
    and p.city = p_city
    and not (p.id = any(p_exclude_ids))
    and (p_budget_max_inr is null or b.nightly_rate <= p_budget_max_inr)
    and (p_budget_min_inr is null or b.nightly_rate >= p_budget_min_inr)
    and (cardinality(p_required_amenities) = 0 or p.amenities @> p_required_amenities)
    and (cardinality(p_property_types) = 0 or p.type = any(p_property_types))
    and (not p_needs_local_id         or p.local_id_accepted)
    and (not p_needs_couple_friendly  or p.unmarried_couples_allowed)
    and (not p_needs_pets             or p.pets_allowed)
    and (
      p_near_geo is null or p_radius_km is null
      or st_dwithin(p.geo, p_near_geo, p_radius_km * 1000)
    )
)
select
  c.id,
  c.name,
  c.locality,
  c.nightly_rate,
  c.total_price,
  c.avg_rating,
  c.distance_km,
  round(c.semantic_score, 4),
  round((
      0.50 * c.semantic_score
    + 0.20 * coalesce(c.avg_rating / 5.0, 0.6)
    + 0.20 * case
               when p_budget_max_inr is null then 0.7
               -- reward sitting comfortably inside budget, not at the ceiling
               else greatest(0, 1 - (c.nightly_rate::numeric / p_budget_max_inr))
             end
    + 0.10 * coalesce(c.popularity_score, 0.3)
  )::numeric, 4) as final_score
from candidates c
order by final_score desc
limit p_limit;
$$;

-- Weights live in one place on purpose. When someone in review asks
-- "why is this hotel first", the answer is four numbers you can point
-- at, not a model checkpoint.
