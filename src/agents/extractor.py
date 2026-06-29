import logging
from io import BytesIO
from pydantic import BaseModel, Field
import pypdf
import docx
from src import db
from src.llm_client import run_agent_with_fallback

logger = logging.getLogger("DocumentExtractor")

class ExtractedRequirement(BaseModel):
    text: str = Field(description="The requirement statement extracted from the document.")
    category: str = Field(description="The category: functional, non_functional, constraint, or assumption.")
    subcategory: str = Field(description="For non_functional, specify subcategory: performance, security, usability, scalability, reliability, maintainability. For others leave empty.")
    priority: str = Field(description="The MoSCoW priority: must, should, could, or wont.")
    excerpt: str = Field(description="The exact text excerpt or sentence from the document where this requirement was identified.")

class ExtractionResult(BaseModel):
    requirements: list[ExtractedRequirement]

def extract_text_from_pdf(file_bytes: bytes) -> str:
    pdf = pypdf.PdfReader(BytesIO(file_bytes))
    text = ""
    for page in pdf.pages:
        page_text = page.extract_text()
        if page_text:
            text += page_text + "\n"
    return text

def extract_text_from_docx(file_bytes: bytes) -> str:
    doc = docx.Document(BytesIO(file_bytes))
    text = ""
    for paragraph in doc.paragraphs:
        if paragraph.text:
            text += paragraph.text + "\n"
    return text

async def run_document_extractor(project_id: str, doc_id: str, file_text: str):
    instructions = """You are a Requirements Ingestion Agent.
Your job is to read the raw text of an uploaded document and extract a structured list of candidate requirements.

Follow these rules strictly:
- Extract Functional Requirements, Non-Functional Requirements, Constraints, and Assumptions.
- Map Non-Functional Requirements to one of these subcategories: performance, security, usability, scalability, reliability, maintainability.
- Map priority to MoSCoW scale (must, should, could, wont).
- Keep exact excerpts in the source reference excerpt field. Do not summarize the excerpt.
- Do NOT editorialize or invent requirements not explicitly mentioned in the source text.
"""

    prompt = f"""
Analyze this document text and extract all candidate requirements:

--- BEGIN DOCUMENT TEXT ---
{file_text}
--- END DOCUMENT TEXT ---
"""

    parsed_result = await run_agent_with_fallback(
        agent_name="DocumentExtractor",
        instructions=instructions,
        prompt=prompt,
        response_schema=ExtractionResult
    )
    
    extracted_reqs = parsed_result.get("requirements", [])
    
    # Save requirements to database
    for req in extracted_reqs:
        # Check if this requirement statement is already present in this project
        # to avoid double insertion on re-runs
        existing = db.get_requirements(project_id)
        is_duplicate = False
        for ex in existing:
            if ex["text"].strip().lower() == req["text"].strip().lower():
                is_duplicate = True
                break
                
        if not is_duplicate:
            new_req = db.add_requirement(
                project_id=project_id,
                text=req["text"],
                category=req["category"],
                subcategory=req["subcategory"] or None,
                priority=req["priority"] or None,
                status="draft"
            )
            if new_req:
                # Add source reference
                db.add_source_ref(
                    requirement_id=new_req["id"],
                    source_type="document",
                    ref_id=doc_id,
                    excerpt=req["excerpt"]
                )
    
    logger.info(f"Ingested {len(extracted_reqs)} candidate requirements from document ID {doc_id}")
