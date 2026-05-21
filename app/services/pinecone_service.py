import logging
from typing import List, Dict, Any
from pinecone import Pinecone
from langchain_openai import OpenAIEmbeddings
from app.config import settings

logger = logging.getLogger(__name__)

class PineconeService:
    def __init__(self):
        self.embeddings = OpenAIEmbeddings(
            openai_api_key=settings.OPENAI_API_KEY,
            model="text-embedding-3-small"
        )
        self.pc = None
        self.index = None
        if settings.PINECONE_API_KEY:
            try:
                self.pc = Pinecone(api_key=settings.PINECONE_API_KEY)
                self.index = self.pc.Index(settings.PINECONE_INDEX_NAME)
                logger.info(f"Connected to Pinecone index: {settings.PINECONE_INDEX_NAME}")
            except Exception as e:
                logger.error(f"Failed to connect to Pinecone index: {e}")
        else:
            logger.warning("Pinecone API key is not set. RAG retrieval will return empty results.")

    async def search(self, org_id: str, branch_id: str, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Queries Pinecone isolated by namespace: '{org_id}__{branch_id}'.
        If Pinecone is not connected, returns an empty list.
        """
        namespace = f"{org_id}__{branch_id}"
        logger.info(f"Querying KB with namespace: {namespace} for query: {query}")
        
        if not self.pc or not self.index:
            logger.warning("Pinecone not configured. Returning empty search results.")
            return []
            
        try:
            # Generate query embedding
            query_vector = await self.embeddings.aembed_query(query)
            
            # Query within isolated namespace using defense-in-depth metadata filters
            response = self.index.query(
                vector=query_vector,
                top_k=top_k,
                namespace=namespace,
                filter={
                    "org_id": org_id,
                    "branch_id": branch_id
                },
                include_metadata=True
            )
            
            results = []
            for match in response.get("matches", []):
                results.append({
                    "id": match.get("id"),
                    "score": match.get("score"),
                    "text": match.get("metadata", {}).get("text", ""),
                    "metadata": match.get("metadata", {})
                })
            return results
            
        except Exception as e:
            logger.error(f"Error querying Pinecone: {e}")
            return []
