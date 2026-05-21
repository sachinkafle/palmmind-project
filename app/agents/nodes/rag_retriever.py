import logging
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from app.config import settings
from app.agents.state import ConversationState
from app.services.pinecone_service import PineconeService

logger = logging.getLogger(__name__)

class RAGRetrieverNode:
    def __init__(self, pinecone_service: PineconeService):
        self.pinecone_service = pinecone_service
        self.llm = ChatOpenAI(
            openai_api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            temperature=0.3
        )
        
        self.system_prompt = (
            "You are a helpful knowledge assistant representing Organization: '{org_id}' and Branch: '{branch_id}'.\n"
            "Answer the user's question accurately using ONLY the retrieved knowledge base facts below. "
            "If the answer is not found in the context, politely state that you don't know or suggest "
            "scheduling an appointment with our sales reps for more customized details.\n\n"
            "Retrieved Tenant Context:\n"
            "---------------------\n"
            "{context}\n"
            "---------------------\n"
        )
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", self.system_prompt),
            ("placeholder", "{messages}")
        ])

    async def __call__(self, state: ConversationState) -> Dict[str, Any]:
        logger.info(f"Running rag_retriever node for session: {state.get('session_id')}")
        messages = state.get("messages", [])
        org_id = state.get("org_id")
        branch_id = state.get("branch_id")
        
        if not messages:
            return {"response": "No query provided."}
            
        last_user_msg = messages[-1].content
        
        # 1. Fetch relevant chunks from Pinecone (multi-tenant)
        docs = await self.pinecone_service.search(
            org_id=org_id,
            branch_id=branch_id,
            query=last_user_msg,
            top_k=3
        )
        
        # Compile context string
        context_str = "\n".join([f"- {doc['text']}" for doc in docs])
        logger.info(f"Retrieved {len(docs)} knowledge chunks for context.")
        
        # 2. Call LLM to generate reply
        try:
            chain = self.prompt | self.llm
            result = await chain.ainvoke({
                "org_id": org_id,
                "branch_id": branch_id,
                "context": context_str if context_str else "No explicit knowledge base details found for this query.",
                "messages": messages
            })
            
            return {
                "rag_context": [doc["text"] for doc in docs],
                "response": result.content,
                "messages": [result]
            }
        except Exception as e:
            logger.error(f"Error during RAG generation: {e}")
            fallback_text = "I encountered an issue retrieving the exact information. Let's get you set up for a quick call to answer everything!"
            return {
                "response": fallback_text,
                "messages": [AIMessage(content=fallback_text)]
            }
