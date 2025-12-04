"""Ollama server management - check and auto-start if needed"""
import asyncio
import subprocess
import platform
import shutil
from typing import Optional
import requests
from core.config import settings
from core.logging_config import get_logger

logger = get_logger(__name__)


class OllamaManager:
    """Manages Ollama server lifecycle"""
    
    def __init__(self):
        self.base_url = settings.OLLAMA_BASE_URL
        self.ollama_process: Optional[subprocess.Popen] = None
        self.is_running = False
    
    def is_ollama_installed(self) -> bool:
        """Check if Ollama is installed on the system"""
        return shutil.which("ollama") is not None
    
    def is_server_running(self) -> bool:
        """Check if Ollama server is already running"""
        try:
            connection_timeout = getattr(settings, 'OLLAMA_CONNECTION_TIMEOUT', 5)
            response = requests.get(f"{self.base_url}/api/tags", timeout=connection_timeout)
            return response.status_code == 200
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            return False
        except Exception as e:
            logger.debug(f"Ollama connection check error: {e}")
            return False
    
    async def start_ollama_server(self) -> bool:
        """Start Ollama server asynchronously if not running"""
        # Check if already running
        if self.is_server_running():
            logger.info("✅ Ollama server is already running")
            self.is_running = True
            return True
        
        # Check if Ollama is installed
        if not self.is_ollama_installed():
            logger.warning("⚠️  Ollama is not installed. Please install it from https://ollama.ai")
            logger.warning("   The application will continue, but LLM features may not work.")
            return False
        
        # Start Ollama server in background
        try:
            logger.info("🔄 Starting Ollama server...")
            
            # Determine the command based on OS
            system = platform.system().lower()
            
            if system == "windows":
                # On Windows, use CREATE_NO_WINDOW to hide console window
                # Use CREATE_NEW_PROCESS_GROUP for better process management
                creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
                self.ollama_process = subprocess.Popen(
                    ["ollama", "serve"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    creationflags=creation_flags,
                    start_new_session=True
                )
            else:
                # On Linux/Mac, use nohup-like behavior
                self.ollama_process = subprocess.Popen(
                    ["ollama", "serve"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    start_new_session=True
                )
            
            # Wait a bit for server to start
            await asyncio.sleep(3)
            
            # Verify it's running
            max_retries = 10
            retry_count = 0
            while retry_count < max_retries:
                if self.is_server_running():
                    logger.info("✅ Ollama server started successfully")
                    self.is_running = True
                    return True
                await asyncio.sleep(1)
                retry_count += 1
            
            logger.warning("⚠️  Ollama server process started but not responding. It may still be initializing.")
            logger.warning("   The application will continue, but LLM features may not work until Ollama is ready.")
            return False
            
        except FileNotFoundError:
            logger.error("❌ Ollama executable not found. Please ensure Ollama is installed and in PATH.")
            return False
        except Exception as e:
            logger.error(f"❌ Failed to start Ollama server: {e}")
            return False
    
    async def ensure_ollama_running(self) -> bool:
        """Ensure Ollama server is running, start if needed"""
        if self.is_server_running():
            logger.info("✅ Ollama server is running")
            self.is_running = True
            return True
        
        logger.info("🔄 Ollama server is not running. Attempting to start...")
        return await self.start_ollama_server()
    
    def stop_ollama_server(self):
        """Stop the Ollama server if we started it"""
        if self.ollama_process:
            try:
                self.ollama_process.terminate()
                self.ollama_process.wait(timeout=5)
                logger.info("✅ Ollama server stopped")
            except subprocess.TimeoutExpired:
                self.ollama_process.kill()
                logger.warning("⚠️  Ollama server force-killed")
            except Exception as e:
                logger.error(f"❌ Error stopping Ollama server: {e}")
            finally:
                self.ollama_process = None
                self.is_running = False


# Global instance
ollama_manager = OllamaManager()

