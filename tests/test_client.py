import unittest
from unittest.mock import patch, mock_open, MagicMock
import json
import os
from zerollm import ZeroLLM

class TestZeroLLM(unittest.TestCase):
    
    def setUp(self):
        # Setting a dummy API key for testing
        self.api_key = "test_key_12345"
        self.client = ZeroLLM(
            api_key=self.api_key,
            site_url="http://test.com",
            app_name="TestApp",
            config_file="test_cache.json"
        )

    def test_init_with_env_var(self):
        """Test that the client can load the API key from environment variables."""
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "env_key_6789"}):
            client = ZeroLLM()
            self.assertEqual(client.api_key, "env_key_6789")

    def test_init_missing_key(self):
        """Test that ValueError is raised if API key is completely missing."""
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                ZeroLLM(api_key=None)

    @patch("requests.get")
    def test_fetch_free_models(self, mock_get):
        """Test filtering free models based on pricing details."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {
                    "id": "model-free-1",
                    "pricing": {"prompt": "0", "completion": "0"}
                },
                {
                    "id": "model-free-2",
                    "pricing": {"prompt": 0.0, "completion": 0.0} # Numeric 0
                },
                {
                    "id": "model-paid",
                    "pricing": {"prompt": "0.0001", "completion": "0.0002"}
                },
                {
                    "id": "model-invalid",
                    "pricing": {"prompt": "abc", "completion": "0"}
                }
            ]
        }
        mock_get.return_value = mock_response
        
        free_models = self.client._fetch_free_models()
        self.assertEqual(len(free_models), 2)
        self.assertIn("model-free-1", free_models)
        self.assertIn("model-free-2", free_models)
        self.assertNotIn("model-paid", free_models)

    @patch("requests.get")
    @patch("builtins.open", new_callable=mock_open)
    @patch("os.path.exists")
    def test_get_or_select_model_cached(self, mock_exists, mock_file, mock_get):
        """Test that the cached model is preferred when it exists."""
        mock_exists.return_value = True
        mock_file.return_value.read.return_value = json.dumps({"model_id": "cached-model-id"})
        
        selected = self.client._get_or_select_model()
        self.assertEqual(selected, "cached-model-id")
        mock_get.assert_not_called()

    @patch("requests.get")
    @patch("os.path.exists")
    def test_get_or_select_model_new(self, mock_exists, mock_get):
        """Test selecting a new model randomly when no cache is available."""
        mock_exists.return_value = False
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {"id": "free-model-A", "pricing": {"prompt": "0", "completion": "0"}},
                {"id": "free-model-B", "pricing": {"prompt": "0", "completion": "0"}}
            ]
        }
        mock_get.return_value = mock_response
        
        # Avoid file write crashes for this test by mocking open
        with patch("builtins.open", mock_open()):
            selected = self.client._get_or_select_model(force_new=True)
            self.assertIn(selected, ["free-model-A", "free-model-B"])

    def test_chat_messages_auto_conversion(self):
        """Test that string prompts are automatically converted to OpenAI message structures."""
        # We will mock the post request and get_or_select_model to check arguments
        with patch.object(self.client, "_get_or_select_model", return_value="dummy-model"), \
             patch("requests.post") as mock_post:
            
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "choices": [{"message": {"content": "Hello user!"}}]
            }
            mock_post.return_value = mock_response
            
            # Pass a string directly
            res = self.client.chat("Hello there!")
            
            self.assertEqual(res, "Hello user!")
            
            # Verify the converted payload structure
            called_args, called_kwargs = mock_post.call_args
            payload = called_kwargs["json"]
            self.assertEqual(payload["messages"], [{"role": "user", "content": "Hello there!"}])

    @patch("requests.post")
    def test_chat_retry_on_failure(self, mock_post):
        """Test that the chat method automatically blacklists failing models and retries."""
        # Let's say we have 2 free models.
        # First call to post will fail, second call to post will succeed.
        mock_response_fail = MagicMock()
        mock_response_fail.status_code = 500
        
        mock_response_success = MagicMock()
        mock_response_success.status_code = 200
        mock_response_success.json.return_value = {
            "choices": [{"message": {"content": "Successful response!"}}]
        }
        
        mock_post.side_effect = [mock_response_fail, mock_response_success]
        
        # Mock get_or_select_model to return "model-A" on first call, "model-B" on second
        with patch.object(self.client, "_get_or_select_model") as mock_select:
            mock_select.side_effect = ["model-A", "model-B"]
            
            res = self.client.chat("Hello!")
            
            self.assertEqual(res, "Successful response!")
            self.assertEqual(mock_post.call_count, 2)
            
            # Check that model-A was excluded on the second select call
            first_select_args = mock_select.call_args_list[0]
            second_select_args = mock_select.call_args_list[1]
            
            # In the second selection, exclude_models should contain "model-A"
            self.assertIn("model-A", second_select_args[1]["exclude_models"])

if __name__ == "__main__":
    unittest.main()
