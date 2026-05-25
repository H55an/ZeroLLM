import os
import json
import random
import logging
import requests
from typing import List, Dict, Union, Optional

# Set up package-specific logger
logger = logging.getLogger("zerollm")
logger.addHandler(logging.NullHandler())

class ZeroLLM:
    """
    A smart, lightweight client to connect to completely free LLMs via OpenRouter.
    Handles automatic model discovery, load rotation, caching, and robust retries.
    """
    def __init__(
        self, 
        api_key: Optional[str] = None, 
        site_url: str = "http://localhost", 
        app_name: str = "ZeroLLM_App", 
        config_file: str = "zerollm_cache.json",
        verbose: bool = False
    ):
        """
        Initialize the ZeroLLM client.
        
        :param api_key: OpenRouter API key. If not provided, falls back to OPENROUTER_API_KEY environment variable.
        :param site_url: App homepage URL (OpenRouter requirements).
        :param app_name: App name (OpenRouter requirements).
        :param config_file: File path for caching the selected working model.
        :param verbose: If True, enables debug/info logging output to the console.
        """
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ValueError(
                "API key must be provided either as an argument or set via the OPENROUTER_API_KEY environment variable."
            )
            
        self.site_url = site_url
        self.app_name = app_name
        self.config_file = config_file
        self._cached_model = None
        self.base_url = "https://openrouter.ai/api/v1"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": self.site_url,
            "X-Title": self.app_name,
            "Content-Type": "application/json"
        }

        # Configure verbose logging to console if requested
        if verbose:
            logger.setLevel(logging.INFO)
            if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
                sh = logging.StreamHandler()
                sh.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
                logger.addHandler(sh)

    def _fetch_free_models(self) -> List[str]:
        """Fetch list of completely free models from OpenRouter API"""
        logger.info("Searching for free models...")
        try:
            response = requests.get(f"{self.base_url}/models", timeout=30)
            response.raise_for_status()
            data = response.json()
            
            free_models = []
            for model in data.get("data", []):
                pricing = model.get("pricing", {})
                try:
                    # Convert to float to robustly check if mathematically zero (handles string, integer, or float)
                    prompt_price = float(pricing.get("prompt", 0))
                    completion_price = float(pricing.get("completion", 0))
                    
                    if prompt_price == 0.0 and completion_price == 0.0:
                        free_models.append(model["id"])
                except (ValueError, TypeError):
                    continue
            
            logger.info(f"Discovered {len(free_models)} free models.")
            return free_models
        except Exception as e:
            logger.error(f"Failed to fetch models from OpenRouter: {e}")
            return []

    def _get_or_select_model(self, force_new: bool = False, exclude_models: Optional[set] = None) -> Optional[str]:
        """
        Get the currently active cached model, or select a new one randomly from available free models.
        
        :param force_new: If True, bypass caching and force-select a new model.
        :param exclude_models: Set of models to exclude from selection (used during retry loops).
        """
        exclude_models = exclude_models or set()

        # 1. Try returning in-memory cache first if applicable
        if not force_new and self._cached_model and self._cached_model not in exclude_models:
            return self._cached_model

        # 2. Try reading from the persistent cache file
        if not force_new and os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r") as f:
                    data = json.load(f)
                    cached_val = data.get("model_id")
                    if cached_val and cached_val not in exclude_models:
                        self._cached_model = cached_val
                        return cached_val
            except Exception as e:
                logger.debug(f"Failed to read cache file: {e}")

        # 3. Fetch free models and randomly select one
        free_models = self._fetch_free_models()
        if exclude_models:
            free_models = [m for m in free_models if m not in exclude_models]

        if free_models:
            selected_model = random.choice(free_models)
            logger.info(f"Randomly selected model: {selected_model}")
            
            # Save to in-memory cache
            self._cached_model = selected_model
            
            # Save to persistent file cache (gracefully ignoring write failures)
            try:
                with open(self.config_file, "w") as f:
                    json.dump({"model_id": selected_model}, f)
            except Exception as e:
                logger.warning(f"Could not write cache to file '{self.config_file}': {e}")
                
            return selected_model
        
        logger.warning("No free models found or all available free models have been excluded.")
        return None

    def chat(self, messages: Union[str, List[Dict[str, str]]], temperature: float = 0.7) -> Optional[str]:
        """
        Send a chat message or dialogue history to the free LLM with smart retries and error handling.
        
        :param messages: A single prompt string, or a list of OpenAI-style message dictionaries.
        :param temperature: LLM creativity temperature (0.0 to 1.0).
        :return: The generated response text from the model, or None if all attempts failed.
        """
        # Auto-convert string input into structured message dicts
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        elif not isinstance(messages, list):
            raise TypeError("messages must be a string or a list of OpenAI-style message dictionaries.")

        failed_models = set()
        max_attempts = 3

        for attempt in range(max_attempts):
            # Force a new model selection on subsequent retry attempts
            force_new = (attempt > 0)
            current_model = self._get_or_select_model(force_new=force_new, exclude_models=failed_models)
            
            if not current_model:
                logger.warning("No alternative free models available to attempt.")
                break

            payload = {
                "model": current_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": 2000 
            }

            try:
                logger.info(f"⏳ Attempt {attempt + 1}/{max_attempts}: Sending request to {current_model}...")
                
                # Keep request timeout reasonably generous as free models can be slow
                response = requests.post(
                    f"{self.base_url}/chat/completions", 
                    headers=self.headers, 
                    json=payload,
                    timeout=60
                )
                
                # 1. Check HTTP response status
                if response.status_code != 200:
                    logger.error(f"⚠️ HTTP Error {response.status_code} from {current_model}")
                    logger.debug(f"Response Body: {response.text}")
                    failed_models.add(current_model)
                    continue

                # 2. Check JSON validity
                try:
                    data = response.json()
                except json.JSONDecodeError:
                    logger.error(f"⚠️ Invalid JSON received from {current_model}")
                    failed_models.add(current_model)
                    continue

                # 3. Check for API-level errors
                if "error" in data:
                    logger.error(f"⚠️ OpenRouter API Error: {data['error']}")
                    failed_models.add(current_model)
                    continue
                
                if "choices" not in data or len(data["choices"]) == 0:
                    logger.error(f"⚠️ Empty choices in API response: {data}")
                    failed_models.add(current_model)
                    continue

                # ✅ Success!
                content = data['choices'][0]['message'].get('content')
                if content is not None:
                    return content
                else:
                    logger.warning(f"Received empty content field from {current_model}.")
                    failed_models.add(current_model)

            except requests.exceptions.Timeout:
                logger.error(f"❌ Timeout: Model {current_model} took too long to respond.")
                failed_models.add(current_model)
            except Exception as e:
                logger.error(f"❌ Unexpected Error with {current_model}: {e}")
                failed_models.add(current_model)

        logger.error("❌ All ZeroLLM attempts failed.")
        return None
