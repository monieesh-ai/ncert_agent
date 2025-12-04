"""Ollama client for local LLM inference"""
import requests
import json
from typing import List, Dict, Optional
from core.config import settings
from core.logging_config import get_logger

logger = get_logger(__name__)


class OllamaClient:
    """Simple Ollama client compatible with OpenAI-style API"""
    
    def __init__(self, base_url: str = None, model: str = None):
        self.base_url = base_url or settings.OLLAMA_BASE_URL
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = settings.OLLAMA_TIMEOUT
        
    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = -1,  # -1 means unlimited for Ollama
        stream: bool = False
    ) -> Dict:
        """
        Create a chat completion using Ollama API
        Compatible with OpenAI's chat.completions.create() format
        """
        # Check connection first with shorter timeout
        if not self.check_connection():
            raise Exception("Ollama server is not running. Please start it with: ollama serve")
        
        # Convert messages to Ollama format
        prompt = self._messages_to_prompt(messages)
        
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": stream,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens if max_tokens > 0 else -1,  # -1 means unlimited for Ollama
            }
        }
        
        try:
            response = requests.post(
                url,
                json=payload,
                timeout=self.timeout
            )
            response.raise_for_status()
            
            result = response.json()
            
            # Get the response content
            response_content = result.get("response", "")
            
            # Check if response was complete (Ollama returns "done": true when complete)
            is_done = result.get("done", False)
            finish_reason = "stop" if is_done else "length"  # "length" means it was truncated
            
            # Convert Ollama response to OpenAI-compatible format
            return {
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": response_content
                    },
                    "finish_reason": finish_reason
                }],
                "model": self.model,
                "usage": {
                    "total_tokens": result.get("total_duration", 0) // 1000000  # approximate
                }
            }
        except requests.exceptions.Timeout as e:
            logger.error(f"Ollama API Timeout: Request took longer than {self.timeout} seconds")
            raise Exception(f"Ollama request timed out after {self.timeout} seconds. The model might be too slow or Ollama is not responding.")
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Ollama Connection Error: Cannot connect to Ollama at {self.base_url}")
            raise Exception("Cannot connect to Ollama server. Please ensure Ollama is running: ollama serve")
        except requests.exceptions.RequestException as e:
            logger.error(f"Ollama API Error: {e}")
            raise Exception(f"Failed to connect to Ollama: {e}")
    
    def _messages_to_prompt(self, messages: List[Dict[str, str]]) -> str:
        """Convert OpenAI-style messages to a single prompt for Ollama"""
        prompt_parts = []
        
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            
            if role == "system":
                prompt_parts.append(f"System: {content}")
            elif role == "user":
                prompt_parts.append(f"User: {content}")
            elif role == "assistant":
                prompt_parts.append(f"Assistant: {content}")
        
        # Add final prompt for assistant response
        prompt_parts.append("Assistant:")
        
        return "\n\n".join(prompt_parts)
    
    def check_connection(self) -> bool:
        """Check if Ollama server is running"""
        try:
            connection_timeout = getattr(settings, 'OLLAMA_CONNECTION_TIMEOUT', 5)
            response = requests.get(f"{self.base_url}/api/tags", timeout=connection_timeout)
            return response.status_code == 200
        except requests.exceptions.Timeout:
            logger.warning(f"Ollama connection check timed out after {connection_timeout} seconds")
            return False
        except requests.exceptions.ConnectionError:
            return False
        except Exception as e:
            logger.warning(f"Ollama connection check failed: {e}")
            return False
    
    def list_models(self) -> List[str]:
        """List available Ollama models"""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if response.status_code == 200:
                data = response.json()
                return [model["name"] for model in data.get("models", [])]
            return []
        except:
            return []


# OpenAI-compatible wrapper class
class ChatCompletions:
    """Wrapper to make Ollama client compatible with OpenAI client structure"""
    
    def __init__(self, client: OllamaClient):
        self.client = client
    
    def create(
        self,
        model: str = None,
        messages: List[Dict] = None,
        temperature: float = 0.7,
        max_tokens: int = 1500,
        **kwargs
    ):
        """OpenAI-compatible create method"""
        # Create a simple response object
        response_data = self.client.chat_completion(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        # Return object with choices attribute
        class Response:
            def __init__(self, data):
                self.choices = [Choice(c) for c in data["choices"]]
                self.model = data.get("model")
                self.usage = data.get("usage")
        
        class Choice:
            def __init__(self, choice_data):
                self.message = Message(choice_data["message"])
                self.finish_reason = choice_data.get("finish_reason")
        
        class Message:
            def __init__(self, msg_data):
                self.role = msg_data.get("role")
                self.content = msg_data.get("content")
        
        return Response(response_data)


class Chat:
    """Wrapper to match OpenAI's client.chat structure"""
    
    def __init__(self, ollama_client: OllamaClient):
        self.completions = ChatCompletions(ollama_client)


class OllamaClientWrapper:
    """Full wrapper to match OpenAI client structure: client.chat.completions.create()"""
    
    def __init__(self):
        self.ollama = OllamaClient()
        self.chat = Chat(self.ollama)
    
    def check_connection(self):
        """Check if Ollama is running"""
        return self.ollama.check_connection()

