import logging
from pydantic import BaseModel, Field
from src import db
from src.llm_client import run_agent_with_fallback

logger = logging.getLogger("SRSGenerator")

async def run_srs_generator(project_id: str) -> str:
    # 1. Fetch project and requirements
    project = db.get_project(project_id)
    project_name = project.get("name", "")
    project_type = project.get("project_type", "")
    
    requirements = db.get_requirements(project_id)
    
    # Format requirements and trace info
    reqs_list = []
    trace_list = []
    
    for idx, r in enumerate(requirements):
        req_ref = f"REQ-{idx+1:03d}"
        req_text = f"ID: {r['id']} ({req_ref}) | Category: {r['category']} | Subcategory: {r['subcategory'] or 'N/A'} | Priority: {r['priority'] or 'Undeclared'} | Status: {r['status']}\nStatement: {r['text']}"
        reqs_list.append(req_text)
        
        # Fetch source references
        refs = db.get_source_refs(r["id"])
        ref_details = []
        for ref in refs:
            ref_details.append(f"Source Type: {ref['source_type']} | Excerpt: '{ref['excerpt']}'")
        
        ref_str = ", ".join(ref_details) if ref_details else "Interviewer chat consensus"
        trace_list.append(f"- {req_ref} -> {ref_str}")
        
    reqs_str = "\n\n".join(reqs_list) if reqs_list else "No requirements recorded."
    traceability_str = "\n".join(trace_list) if trace_list else "No traceability references found."

    instructions = """You are an expert Systems Architect and Technical Writer specializing in creating IEEE-standard documentation.
Your job is to assemble all project metadata and confirmed requirements into a formal Software Requirements Specification (SRS) document following the ISO/IEC/IEEE 29148 format.

The SRS document must contain the following exact structure:
1. Introduction
   - 1.1 Purpose
   - 1.2 Scope
   - 1.3 Definitions, Acronyms, and Abbreviations
   - 1.4 References
2. Overall Description
   - 2.1 Product Perspective
   - 2.2 Product Functions
   - 2.3 User Classes and Characteristics
   - 2.4 Design and Implementation Constraints
   - 2.5 Assumptions and Dependencies
3. Specific Requirements (organized by category: Functional, Constraints, Assumptions, each with a unique IEEE identifier like REQ-001)
4. Non-Functional Requirements (organized by subcategory: performance, security, usability, scalability, reliability, maintainability)
5. Verification & Acceptance Criteria (a verification method/test case for each requirement)
6. Appendices
   - 6.1 Traceability Matrix (mapping REQ-001 etc. block back to their sources)
   - 6.2 Glossary

CRITICAL WRITING STYLES:
- Keep the tone formal, objective, and engineering-focused.
- Do NOT use em dashes (—) in any generated text (use colons, hyphens, or write around them).
- Make sure every requirement statement matches the confirmed list exactly.
- Build the traceability matrix accurately mapping the REQ identifiers to the source references provided.
- Do not output any notes, conversational introductions, or commentary. Only output the raw markdown.
"""

    prompt = f"""
Generate the SRS document for:
Project Name: {project_name}
Project Type: {project_type}

--- SOURCE GATHERED REQUIREMENTS ---
{reqs_str}

--- TRACEABILITY REFERENCES ---
{traceability_str}
"""

    markdown_content = await run_agent_with_fallback(
        agent_name="SRSGenerator",
        instructions=instructions,
        prompt=prompt,
        response_schema=None
    )
    
    return markdown_content
