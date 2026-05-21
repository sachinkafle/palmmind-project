import os
import sys
import json
import asyncio
import logging

# Ensure project root directory is in sys.path for relative imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pinecone import Pinecone
from langchain_openai import OpenAIEmbeddings
from app.config import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

async def seed_pinecone():
    if not settings.PINECONE_API_KEY:
        logger.error("PINECONE_API_KEY is not configured in settings or .env file.")
        logger.info("Please set PINECONE_API_KEY and OPENAI_API_KEY to seed data.")
        return

    # Load seed JSON file
    script_dir = os.path.dirname(os.path.abspath(__file__))
    seed_json_path = os.path.join(script_dir, "seed_data.json")
    
    if not os.path.exists(seed_json_path):
        logger.error(f"Seed data file not found at: {seed_json_path}")
        return

    with open(seed_json_path, "r") as f:
        seed_data = json.load(f)

    logger.info("Initializing Pinecone client...")
    pc = Pinecone(api_key=settings.PINECONE_API_KEY)
    
    index_name = settings.PINECONE_INDEX_NAME
    existing_indexes = [idx.name for idx in pc.list_indexes()]
    
    if index_name not in existing_indexes:
        logger.warning(f"Pinecone index '{index_name}' does not exist.")
        logger.info(
            f"Please create a serverless index named '{index_name}' "
            f"with 1536 dimensions (for OpenAI embeddings) in your Pinecone console."
        )
        return

    logger.info(f"Connected to Pinecone index: '{index_name}'")
    index = pc.Index(index_name)

    logger.info("Initializing OpenAI Embeddings...")
    embeddings = OpenAIEmbeddings(
        openai_api_key=settings.OPENAI_API_KEY,
        model="text-embedding-3-small"
    )

    for namespace, documents in seed_data.items():
        logger.info(f"Processing tenant namespace: '{namespace}' ({len(documents)} articles)...")
        
        vectors = []
        for i, text in enumerate(documents):
            try:
                # Generate high-quality embedding vectors asynchronously
                logger.info(f"Generating embedding for chunk {i} in '{namespace}'...")
                embedding_vector = await embeddings.aembed_query(text)
                
                vectors.append({
                    "id": f"chunk-{i}",
                    "values": embedding_vector,
                    "metadata": {
                        "text": text,
                        "namespace": namespace,
                        "org_id": namespace.split("__")[0],
                        "branch_id": namespace.split("__")[1]
                    }
                })
            except Exception as e:
                logger.error(f"Failed to generate embedding for chunk {i}: {e}")
                
        if vectors:
            try:
                logger.info(f"Upserting {len(vectors)} vectors into Pinecone namespace '{namespace}'...")
                index.upsert(vectors=vectors, namespace=namespace)
                logger.info(f"Successfully populated '{namespace}' namespace!")
            except Exception as e:
                logger.error(f"Error during Pinecone upsert for namespace '{namespace}': {e}")
                
    logger.info("Pinecone database seeding routine completed successfully!")

if __name__ == "__main__":
    asyncio.run(seed_pinecone())
