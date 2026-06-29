import os
import json
import asyncio
import random
import logging
from openai import AsyncOpenAI, APIError
from agents import Agent, OpenAIChatCompletionsModel, Runner
from pydantic import BaseModel, ValidationError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("LLMRouting")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "") or "placeholder-key"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "") or "placeholder-key"

# Initialize async client objects
groq_client = AsyncOpenAI(
    api_key=GROQ_API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

gemini_client = AsyncOpenAI(
    api_key=GEMINI_API_KEY,
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
)

# Wrapper models
groq_model = OpenAIChatCompletionsModel(
    model="llama-3.3-70b-versatile",
    openai_client=groq_client
)

gemini_model = OpenAIChatCompletionsModel(
    model="gemini-2.5-flash",
    openai_client=gemini_client
)

async def call_with_backoff(func, *args, max_retries=3, initial_delay=1.0, **kwargs):
    delay = initial_delay
    for attempt in range(max_retries):
        try:
            return await func(*args, **kwargs)
        except APIError as e:
            # Check for Rate Limit (429) or Server Error (5xx)
            if e.status_code == 429 or (e.status_code and e.status_code >= 500):
                if attempt == max_retries - 1:
                    raise e
                # Exponential backoff with jitter
                sleep_time = delay * (1 + random.random() * 0.1)
                logger.warning(f"Transient error {e.status_code}. Retrying in {sleep_time:.2f}s (Attempt {attempt + 1}/{max_retries})...")
                await asyncio.sleep(sleep_time)
                delay *= 2
            else:
                raise e
        except Exception as e:
            raise e

def validate_json_schema(content_str: str, schema: type[BaseModel]):
    # Try parsing string to JSON
    try:
        # Locate JSON block if wrapped in markdown code fence
        clean_str = content_str.strip()
        if clean_str.startswith("```"):
            # Strip first line and last line
            lines = clean_str.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines[-1].startswith("```"):
                lines = lines[:-1]
            clean_str = "\n".join(lines).strip()
        
        parsed_data = json.loads(clean_str)
        if issubclass(schema, BaseModel):
            schema.model_validate(parsed_data)
        return parsed_data
    except (json.JSONDecodeError, ValidationError) as e:
        logger.error(f"Schema validation failed: {str(e)}")
        raise ValueError(f"Output failed validation: {str(e)}")

async def run_agent_with_fallback(
    agent_name: str,
    instructions: str,
    prompt: str,
    response_schema: type[BaseModel] = None,
    tools: list = None
):
    # Determine model & client pairs
    providers = [
        {"name": "groq", "model": groq_model, "client_name": "Groq Llama 3.3"},
        {"name": "gemini", "model": gemini_model, "client_name": "Gemini 2.5 Flash"}
    ]
    
    last_exception = None
    
    for provider in providers:
        model = provider["model"]
        logger.info(f"Running agent '{agent_name}' using provider '{provider['client_name']}'...")
        
        # Build instructions
        current_instructions = instructions
        if response_schema:
            # Provide format constraint context in system prompt
            schema_json = json.dumps(response_schema.model_json_schema(), indent=2)
            current_instructions += f"\n\nCRITICAL: You must return your final answer in valid JSON matching the following schema. Do not output any markdown headers, conversational explanations, or text outside the JSON object.\nSchema:\n{schema_json}"
            
        agent = Agent(
            name=agent_name,
            instructions=current_instructions,
            model=model,
            tools=tools or []
        )
        
        # Primary call execution
        try:
            async def run_call():
                result = await Runner.run(agent, prompt)
                return result.final_output
            
            output = await call_with_backoff(run_call)
            
            # If schema validation is required
            if response_schema:
                try:
                    parsed = validate_json_schema(output, response_schema)
                    logger.info(f"Successfully processed call with '{provider['client_name']}'")
                    return parsed
                except ValueError as val_err:
                    # Retry once with reinforced instruction on the SAME provider
                    logger.warning(f"Malformed JSON on first pass with '{provider['client_name']}'. Retrying once with explicit schema focus...")
                    
                    retry_prompt = f"{prompt}\n\nWARNING: Your previous response was invalid. Ensure your answer is ONLY raw JSON. No markdown code blocks, no explanation text.\nReturn JSON matching schema: {json.dumps(response_schema.model_json_schema())}"
                    
                    async def run_retry_call():
                        result = await Runner.run(agent, retry_prompt)
                        return result.final_output
                        
                    retry_output = await call_with_backoff(run_retry_call)
                    parsed = validate_json_schema(retry_output, response_schema)
                    logger.info(f"Successfully processed retry call with '{provider['client_name']}'")
                    return parsed
            else:
                logger.info(f"Successfully processed conversational call with '{provider['client_name']}'")
                return output
                
        except Exception as provider_err:
            logger.error(f"Provider '{provider['client_name']}' failed with error: {str(provider_err)}")
            last_exception = provider_err
            # Loop and fall back to the next provider in the list
            continue
            
    # If all providers fail
    error_msg = f"All LLM providers failed to execute agent '{agent_name}'. Last error: {str(last_exception)}"
    logger.critical(error_msg)
    raise RuntimeError(error_msg)
