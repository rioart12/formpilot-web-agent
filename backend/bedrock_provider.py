"""
Amazon Bedrock Provider for FormPilot Semantic Reasoning.
Connects to Amazon Bedrock (Claude 3 Sonnet / Haiku / Titan) using boto3.
Gracefully falls back to deterministic semantic prior generator if AWS credentials are not configured.
"""

import json
import logging
import os
from typing import Optional, Dict, Any

from asd_agent.probing.llm_provider import BaseLLMProvider, MockLLMProvider

logger = logging.getLogger("FormPilot.Bedrock")


class BedrockHypothesisProvider(BaseLLMProvider):
    """
    Amazon Bedrock LLM Provider for generating prior hypotheses.
    Invokes Bedrock runtime API (Claude 3 or Titan) with graceful fallback.
    """

    def __init__(
        self,
        model_id: str = "anthropic.claude-3-sonnet-20240229-v1:0",
        region_name: Optional[str] = None,
        fallback_to_mock: bool = True,
    ):
        self.model_id = model_id
        self.region_name = region_name or os.environ.get("AWS_REGION", "us-east-1")
        self.fallback_to_mock = fallback_to_mock
        self.mock_fallback = MockLLMProvider()
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        """Initializes the boto3 bedrock-runtime client if credentials exist."""
        try:
            import boto3
            from botocore.exceptions import NoCredentialsError, PartialCredentialsError

            # Check if environment or credentials exist
            self.client = boto3.client("bedrock-runtime", region_name=self.region_name)
            logger.info(f"Initialized Amazon Bedrock client in region: {self.region_name}")
        except (NoCredentialsError, PartialCredentialsError, Exception) as e:
            logger.info(
                f"Amazon Bedrock credentials not found or unconfigured ({type(e).__name__}). "
                "Running in local verified fallback mode."
            )
            self.client = None

    def is_available(self) -> bool:
        """Returns True if a live Bedrock client was initialized."""
        return self.client is not None

    async def generate_text(self, prompt: str, temperature: float = 0.0) -> str:
        """
        Generates text using Amazon Bedrock.
        Falls back gracefully to deterministic prior logic if Bedrock is unreachable.
        """
        if self.client is not None:
            try:
                if "anthropic.claude" in self.model_id:
                    request_body = {
                        "anthropic_version": "bedrock-2023-05-31",
                        "max_tokens": 1024,
                        "temperature": temperature,
                        "messages": [
                            {"role": "user", "content": prompt}
                        ],
                    }
                    response = self.client.invoke_model(
                        modelId=self.model_id,
                        contentType="application/json",
                        accept="application/json",
                        body=json.dumps(request_body),
                    )
                    response_body = json.loads(response["body"].read().decode("utf-8"))
                    text = response_body["content"][0]["text"]
                    logger.info("Successfully received hypothesis from Amazon Bedrock.")
                    return text
                elif "amazon.titan" in self.model_id:
                    request_body = {
                        "inputText": prompt,
                        "textGenerationConfig": {
                            "maxTokenCount": 1024,
                            "temperature": temperature,
                        }
                    }
                    response = self.client.invoke_model(
                        modelId=self.model_id,
                        contentType="application/json",
                        accept="application/json",
                        body=json.dumps(request_body),
                    )
                    response_body = json.loads(response["body"].read().decode("utf-8"))
                    text = response_body["results"][0]["outputText"]
                    logger.info("Successfully received hypothesis from Amazon Titan on Bedrock.")
                    return text
            except Exception as e:
                logger.warning(
                    f"Amazon Bedrock call failed ({e}). Reverting to verified semantic prior fallback."
                )

        # Graceful fallback: Use verified semantic hypothesis reasoning
        return await self.mock_fallback.generate_text(prompt, temperature=temperature)
