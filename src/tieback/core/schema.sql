-- Rules that must hold whatever the application does live here, not in Python:
--   a user sees only the projects they belong to       (row-level security)
--   the person who ran a check cannot approve its findings, and only approvers can   (trigger)
--   the audit log can be added to, never changed, and every entry seals the one before (grants, trigger)

create table app_user (
  id         int generated always as identity primary key,
  name       text not null,
  key_hash   text not null unique
);

create table project (
  id          int generated always as identity primary key,
  name        text not null,
  budget_usd  numeric(10,4) not null default 5
);

create table membership (
  project_id  int not null references project on delete cascade,
  user_id     int not null references app_user on delete cascade,
  role        text not null check (role in ('analyst', 'approver')),
  primary key (project_id, user_id)
);

create table document (
  id          int generated always as identity primary key,
  project_id  int not null references project on delete cascade,
  kind        text not null check (kind in ('tender', 'addendum', 'quote')),
  supplier    text,
  position    int not null default 0,               -- order of addenda
  body        text not null,
  added_by    int not null references app_user,
  added_at    timestamptz not null default now(),
  check ((kind = 'quote') = (supplier is not null))
);
create unique index one_tender on document (project_id) where kind = 'tender';
create unique index addendum_order on document (project_id, position) where kind = 'addendum';

create table bid_check (
  id           int generated always as identity primary key,
  project_id   int not null references project on delete cascade,
  document_id  int not null references document,
  supplier     text not null,
  total_price  numeric(14,2),
  run_by       int not null references app_user,
  run_at       timestamptz not null default now()
);

create table finding (
  id            int generated always as identity primary key,
  project_id    int not null references project on delete cascade,
  check_id      int not null references bid_check on delete cascade,
  clause        text not null,
  title         text not null,
  requirement   text not null,
  source        text not null,
  verdict       text not null,
  passage       text not null default '',
  against       text not null default '',
  reason        text not null default '',
  outdated      boolean not null default false,
  option_price  numeric(14,2),
  decision      text not null default 'open' check (decision in ('open', 'accepted', 'rejected')),
  decided_by    int references app_user,
  decided_at    timestamptz,
  note          text not null default '',
  unique (check_id, clause)
);

create table llm_call (
  id             bigint generated always as identity primary key,
  project_id     int not null references project on delete cascade,
  tag            text not null,
  model          text not null,
  input_tokens   int not null,
  output_tokens  int not null,
  cost_usd       numeric(12,6) not null,
  latency_ms     int not null,
  at             timestamptz not null default now()
);
create index llm_call_project on llm_call (project_id, at);

create table audit_event (
  id          bigint generated always as identity primary key,
  project_id  int not null references project on delete cascade,
  actor       int not null references app_user,
  action      text not null,
  detail      jsonb not null,
  at          timestamptz not null default clock_timestamp(),
  previous    text not null default '',
  seal        text not null default ''
);

-- Who is asking. Set for each transaction by the service, never by the client.
create function me() returns int language sql stable as
  $$ select nullif(current_setting('app.user_id', true), '')::int $$;

-- Security definer, so the policies below can read membership without recursing into its own policy.
create function my_role(p int) returns text language sql stable security definer set search_path = public as
  $$ select role from membership where project_id = p and user_id = me() $$;

create function authenticate(hash text) returns table (id int, name text) language sql stable security definer set search_path = public as
  $$ select u.id, u.name from app_user u where u.key_hash = hash $$;

create function decide_guard() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if new.decision is distinct from old.decision then
    if old.decision <> 'open' then raise exception 'this finding is already decided' using errcode = 'P0001'; end if;
    if my_role(new.project_id) is distinct from 'approver' then raise exception 'only an approver can decide' using errcode = '42501'; end if;
    if (select run_by from bid_check where id = new.check_id) = me() then
      raise exception 'the person who ran the check cannot decide on its findings' using errcode = '42501';
    end if;
    new.decided_by := me();
    new.decided_at := now();
  end if;
  return new;
end $$;
create trigger decide before update on finding for each row execute function decide_guard();

create function seal_of(e audit_event) returns text language sql immutable as $$
  select encode(sha256(convert_to(concat_ws('|', e.previous, e.project_id, e.actor, e.action, e.detail::text,
         extract(epoch from e.at)::text), 'UTF8')), 'hex')
$$;

create function seal_event() returns trigger language plpgsql security definer set search_path = public as $$
begin
  perform pg_advisory_xact_lock(7311, new.project_id);
  new.actor := me();
  new.at := clock_timestamp();
  new.previous := coalesce((select seal from audit_event where project_id = new.project_id order by id desc limit 1), '');
  new.seal := seal_of(new);
  return new;
end $$;
create trigger seal before insert on audit_event for each row execute function seal_event();

-- The first entry whose seal or link does not match, or null when the log is intact.
create function first_broken_event(p int) returns bigint language sql stable as $$
  select id from (
    select e.id, e.seal, seal_of(e) as expected, e.previous,
           coalesce(lag(e.seal) over (order by e.id), '') as before
    from audit_event e where e.project_id = p) x
  where seal <> expected or previous <> before order by id limit 1
$$;

-- Bids side by side. An option the tender requires is added to the price. A gap without a price is counted, not guessed.
create view bid_comparison with (security_invoker = true) as
  with latest as (
    select distinct on (project_id, supplier) * from bid_check order by project_id, supplier, id desc)
  select c.project_id, c.id as check_id, c.supplier, c.total_price,
         c.total_price + coalesce(sum(f.option_price) filter (where f.verdict = 'option' and f.decision <> 'rejected'), 0) as levelled_price,
         count(*) filter (where f.verdict not in ('met', 'option') and f.decision <> 'rejected') as gaps_without_a_price,
         count(*) filter (where f.verdict <> 'met' and f.decision = 'open') as waiting_for_a_decision,
         rank() over (partition by c.project_id order by c.total_price) as rank_as_quoted
  from latest c join finding f on f.check_id = c.id
  group by c.project_id, c.id, c.supplier, c.total_price;

create view model_usage with (security_invoker = true) as
  select project_id, tag, model, count(*) as calls, sum(cost_usd) as cost_usd,
         percentile_cont(0.5) within group (order by latency_ms) as latency_ms_p50,
         percentile_cont(0.95) within group (order by latency_ms) as latency_ms_p95
  from llm_call group by project_id, tag, model;

do $$ declare t text; begin
  foreach t in array array['document', 'bid_check', 'finding', 'llm_call', 'audit_event'] loop
    execute format('alter table %I enable row level security', t);
    execute format('alter table %I force row level security', t);
    execute format('create policy members on %I using (my_role(project_id) is not null) with check (my_role(project_id) is not null)', t);
  end loop;
end $$;
alter table project enable row level security;
create policy members on project using (my_role(id) is not null);
alter table membership enable row level security;
create policy members on membership for select using (my_role(project_id) is not null);

-- The service logs in as this role. It owns nothing and cannot bypass the policies above.
do $$ begin
  if not exists (select from pg_roles where rolname = 'tieback_app') then create role tieback_app login; end if;
end $$;
grant usage on schema public to tieback_app;
grant select on project, membership, bid_comparison, model_usage to tieback_app;
grant select, insert on document, bid_check, llm_call, audit_event to tieback_app;
grant select, insert on finding to tieback_app;
grant update (decision, note) on finding to tieback_app;
revoke all on app_user from tieback_app;
