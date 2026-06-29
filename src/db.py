import os
from dotenv import load_dotenv
from supabase import create_client, Client, ClientOptions

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://placeholder-project.supabase.co")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "your-supabase-anon-key-here")

options = ClientOptions(flow_type="implicit")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY, options=options)

def get_profile(user_id: str):
    response = supabase.table("profiles").select("*").eq("id", user_id).execute()
    return response.data[0] if response.data else None

def update_theme_preference(user_id: str, theme: str):
    response = supabase.table("profiles").update({"theme_preference": theme}).eq("id", user_id).execute()
    return response.data[0] if response.data else None

def create_project(user_id: str, name: str, project_type: str = None):
    data = {"user_id": user_id, "name": name, "project_type": project_type, "phase": "intake"}
    response = supabase.table("projects").insert(data).execute()
    return response.data[0] if response.data else None

def get_projects(user_id: str):
    response = supabase.table("projects").select("*").eq("user_id", user_id).order("created_at", desc=True).execute()
    return response.data

def get_project(project_id: str):
    response = supabase.table("projects").select("*").eq("id", project_id).execute()
    return response.data[0] if response.data else None

def update_project_phase(project_id: str, phase: str):
    response = supabase.table("projects").update({"phase": phase}).eq("id", project_id).execute()
    return response.data[0] if response.data else None

def get_messages(project_id: str):
    response = supabase.table("messages").select("*").eq("project_id", project_id).order("created_at", desc=False).execute()
    return response.data

def add_message(project_id: str, role: str, content: str):
    data = {"project_id": project_id, "role": role, "content": content}
    response = supabase.table("messages").insert(data).execute()
    return response.data[0] if response.data else None

def get_requirements(project_id: str):
    response = supabase.table("requirements").select("*").eq("project_id", project_id).order("created_at", desc=False).execute()
    return response.data

def add_requirement(project_id: str, text: str, category: str, subcategory: str = None, priority: str = None, status: str = "draft", version: int = 1):
    data = {
        "project_id": project_id,
        "text": text,
        "category": category,
        "subcategory": subcategory,
        "priority": priority,
        "status": status,
        "version": version
    }
    response = supabase.table("requirements").insert(data).execute()
    return response.data[0] if response.data else None

def update_requirement(requirement_id: str, updates: dict):
    response = supabase.table("requirements").update(updates).eq("id", requirement_id).execute()
    return response.data[0] if response.data else None

def delete_requirement(requirement_id: str):
    response = supabase.table("requirements").delete().eq("id", requirement_id).execute()
    return response.data

def get_source_refs(requirement_id: str):
    response = supabase.table("source_refs").select("*").eq("requirement_id", requirement_id).execute()
    return response.data

def add_source_ref(requirement_id: str, source_type: str, ref_id: str, excerpt: str):
    data = {
        "requirement_id": requirement_id,
        "source_type": source_type,
        "ref_id": ref_id,
        "excerpt": excerpt
    }
    response = supabase.table("source_refs").insert(data).execute()
    return response.data[0] if response.data else None

def get_conflict_flags(project_id: str, resolved: bool = False):
    response = supabase.table("conflict_flags").select("*").eq("project_id", project_id).eq("resolved", resolved).execute()
    return response.data

def add_conflict_flag(project_id: str, flag_type: str, related_requirement_ids: list, explanation: str, suggested_question: str = None):
    data = {
        "project_id": project_id,
        "flag_type": flag_type,
        "related_requirement_ids": related_requirement_ids,
        "explanation": explanation,
        "suggested_question": suggested_question,
        "resolved": False
    }
    response = supabase.table("conflict_flags").insert(data).execute()
    return response.data[0] if response.data else None

def resolve_conflict_flag(flag_id: str):
    response = supabase.table("conflict_flags").update({"resolved": True}).eq("id", flag_id).execute()
    return response.data[0] if response.data else None

def get_completeness_scores(project_id: str):
    response = supabase.table("completeness_scores").select("*").eq("project_id", project_id).execute()
    return response.data

def update_completeness_score(project_id: str, category: str, score: float):
    # Check if a score for this category already exists
    existing = supabase.table("completeness_scores").select("id").eq("project_id", project_id).eq("category", category).execute()
    if existing.data:
        response = supabase.table("completeness_scores").update({"score": score, "updated_at": "now()"}).eq("id", existing.data[0]["id"]).execute()
    else:
        data = {"project_id": project_id, "category": category, "score": score}
        response = supabase.table("completeness_scores").insert(data).execute()
    return response.data[0] if response.data else None

def get_topics_covered(project_id: str):
    response = supabase.table("topics_covered").select("*").eq("project_id", project_id).execute()
    return response.data

def add_or_increment_topic(project_id: str, topic: str):
    existing = supabase.table("topics_covered").select("*").eq("project_id", project_id).eq("topic", topic).execute()
    if existing.data:
        new_count = existing.data[0]["follow_up_count"] + 1
        response = supabase.table("topics_covered").update({"follow_up_count": new_count}).eq("id", existing.data[0]["id"]).execute()
    else:
        data = {"project_id": project_id, "topic": topic, "follow_up_count": 1}
        response = supabase.table("topics_covered").insert(data).execute()
    return response.data[0] if response.data else None

def upload_document(project_id: str, file_name: str, file_bytes: bytes):
    file_path = f"{project_id}/{file_name}"
    # Upload file to Supabase storage bucket named 'documents'
    supabase.storage.from_("documents").upload(
        path=file_path,
        file=file_bytes,
        file_options={"cache-control": "3600", "upsert": "true"}
    )
    # Insert record into documents table
    data = {
        "project_id": project_id,
        "file_path": file_path,
        "file_name": file_name,
        "extracted": False
    }
    response = supabase.table("documents").insert(data).execute()
    return response.data[0] if response.data else None

def get_documents(project_id: str):
    response = supabase.table("documents").select("*").eq("project_id", project_id).execute()
    return response.data

def mark_document_extracted(doc_id: str):
    response = supabase.table("documents").update({"extracted": True}).eq("id", doc_id).execute()
    return response.data[0] if response.data else None

def download_document(file_path: str) -> bytes:
    return supabase.storage.from_("documents").download(file_path)

