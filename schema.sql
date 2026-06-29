-- schema.sql
-- Database schema for AI-Powered Requirement Gathering & SRS Generation System

-- Enable UUID extension if not already enabled
create extension if not exists "uuid-ossp";

-- 1. Profiles Table
create table public.profiles (
  id uuid primary key references auth.users on delete cascade not null,
  theme_preference text not null default 'light', -- light | dark
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

-- Enable RLS for profiles
alter table public.profiles enable row level security;

-- Policies for profiles
create policy "Users can view their own profile" on public.profiles
  for select using (auth.uid() = id);

create policy "Users can update their own profile" on public.profiles
  for update using (auth.uid() = id);

-- Trigger to automatically create a profile for new users
create or replace function public.handle_new_user()
returns trigger as $$
begin
  insert into public.profiles (id, theme_preference)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'theme_preference', 'light')
  );
  return new;
end;
$$ language plpgsql security definer;

create or replace trigger on_auth_user_created
  after insert on auth.users
  for each row execute procedure public.handle_new_user();

-- 2. Projects Table
create table public.projects (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users on delete cascade not null,
  name text not null,
  project_type text,
  phase text not null default 'intake', -- intake | interview | extraction | conflict_check | classification | generation | review
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

-- Enable RLS for projects
alter table public.projects enable row level security;

-- Policies for projects
create policy "Users can manage their own projects" on public.projects
  for all using (auth.uid() = user_id);

-- 3. Messages Table
create table public.messages (
  id uuid primary key default gen_random_uuid(),
  project_id uuid references public.projects on delete cascade not null,
  role text not null, -- user | interviewer_agent | system
  content text not null,
  created_at timestamptz default now()
);

-- Enable RLS for messages
alter table public.messages enable row level security;

-- Policies for messages
create policy "Users can manage messages of their own projects" on public.messages
  for all using (
    exists (
      select 1 from public.projects
      where projects.id = project_id
      and projects.user_id = auth.uid()
    )
  );

-- 4. Documents Table
create table public.documents (
  id uuid primary key default gen_random_uuid(),
  project_id uuid references public.projects on delete cascade not null,
  file_path text not null,
  file_name text not null,
  extracted boolean default false,
  created_at timestamptz default now()
);

-- Enable RLS for documents
alter table public.documents enable row level security;

-- Policies for documents
create policy "Users can manage documents of their own projects" on public.documents
  for all using (
    exists (
      select 1 from public.projects
      where projects.id = project_id
      and projects.user_id = auth.uid()
    )
  );

-- 5. Requirements Table
create table public.requirements (
  id uuid primary key default gen_random_uuid(),
  project_id uuid references public.projects on delete cascade not null,
  text text not null,
  category text not null, -- functional | non_functional | constraint | assumption
  subcategory text,
  priority text, -- must | should | could | wont
  status text not null default 'draft', -- draft | clarified | confirmed | conflicted
  version int not null default 1,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

-- Enable RLS for requirements
alter table public.requirements enable row level security;

-- Policies for requirements
create policy "Users can manage requirements of their own projects" on public.requirements
  for all using (
    exists (
      select 1 from public.projects
      where projects.id = project_id
      and projects.user_id = auth.uid()
    )
  );

-- 6. Source References Table
create table public.source_refs (
  id uuid primary key default gen_random_uuid(),
  requirement_id uuid references public.requirements on delete cascade not null,
  source_type text not null, -- chat | document
  ref_id uuid not null,
  excerpt text not null
);

-- Enable RLS for source_refs
alter table public.source_refs enable row level security;

-- Policies for source_refs
create policy "Users can manage source_refs of their own requirements" on public.source_refs
  for all using (
    exists (
      select 1 from public.requirements r
      join public.projects p on r.project_id = p.id
      where r.id = requirement_id
      and p.user_id = auth.uid()
    )
  );

-- 7. Conflict Flags Table
create table public.conflict_flags (
  id uuid primary key default gen_random_uuid(),
  project_id uuid references public.projects on delete cascade not null,
  flag_type text not null, -- ambiguous | contradiction | gap
  related_requirement_ids uuid[] not null,
  explanation text not null,
  suggested_question text,
  resolved boolean default false,
  created_at timestamptz default now()
);

-- Enable RLS for conflict_flags
alter table public.conflict_flags enable row level security;

-- Policies for conflict_flags
create policy "Users can manage conflict_flags of their own projects" on public.conflict_flags
  for all using (
    exists (
      select 1 from public.projects
      where projects.id = project_id
      and projects.user_id = auth.uid()
    )
  );

-- 8. Completeness Scores Table
create table public.completeness_scores (
  id uuid primary key default gen_random_uuid(),
  project_id uuid references public.projects on delete cascade not null,
  category text not null,
  score numeric not null,
  updated_at timestamptz default now()
);

-- Enable RLS for completeness_scores
alter table public.completeness_scores enable row level security;

-- Policies for completeness_scores
create policy "Users can manage completeness_scores of their own projects" on public.completeness_scores
  for all using (
    exists (
      select 1 from public.projects
      where projects.id = project_id
      and projects.user_id = auth.uid()
    )
  );

-- 9. Topics Covered Table
create table public.topics_covered (
  id uuid primary key default gen_random_uuid(),
  project_id uuid references public.projects on delete cascade not null,
  topic text not null,
  follow_up_count int not null default 1,
  created_at timestamptz default now()
);

-- Enable RLS for topics_covered
alter table public.topics_covered enable row level security;

-- Policies for topics_covered
create policy "Users can manage topics_covered of their own projects" on public.topics_covered
  for all using (
    exists (
      select 1 from public.projects
      where projects.id = project_id
      and projects.user_id = auth.uid()
    )
  );
