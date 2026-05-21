import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    # App Settings
    APP_NAME: str = "Multi-Tenant Sales Agent"
    DEBUG: bool = False
    
    # LLM Settings
    OPENAI_API_KEY: str = Field(default="", validation_alias="OPENAI_API_KEY")
    OPENAI_MODEL: str = "gpt-4o-mini"
    
    # Vector DB (Pinecone) Settings
    PINECONE_API_KEY: str = Field(default="", validation_alias="PINECONE_API_KEY")
    PINECONE_INDEX_NAME: str = Field(default="sales-agent", validation_alias="PINECONE_INDEX_NAME")
    
    # MongoDB Settings
    MONGODB_URL: str = Field(default="mongodb://localhost:27017", validation_alias="MONGODB_URL")
    MONGODB_DB_NAME: str = Field(default="sales_agent", validation_alias="MONGODB_DB_NAME")
    
    # Google Calendar Settings (Service Account Path or JSON string)
    GOOGLE_SERVICE_ACCOUNT_JSON: str = Field(default="./credentials.json", validation_alias="GOOGLE_SERVICE_ACCOUNT_JSON")
    
    # SMTP / Email Settings
    SMTP_HOST: str = Field(default="smtp.gmail.com", validation_alias="SMTP_HOST")
    SMTP_PORT: int = Field(default=587, validation_alias="SMTP_PORT")
    SMTP_USER: str = Field(default="", validation_alias="SMTP_USER")
    SMTP_PASSWORD: str = Field(default="", validation_alias="SMTP_PASSWORD")
    FROM_EMAIL: str = Field(default="", validation_alias="FROM_EMAIL")
    
    # Enable reading from .env file
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

# Instantiate a single configuration instance for dependency injection
settings = Settings()
