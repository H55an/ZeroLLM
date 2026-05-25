import os
from zerollm import ZeroLLM

def main():
    # 1. Fetching the API Key (reads from env variable or fallback placeholder)
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        print("Tip: Set the OPENROUTER_API_KEY environment variable to avoid hardcoding your key.")
        api_key = "your_openrouter_api_key"

    # 2. Initialize the client. We set verbose=True to see model selection and rotation in action!
    client = ZeroLLM(
        api_key=api_key if api_key != "your_openrouter_api_key" else None,
        app_name="ZeroLLM_Demo",
        verbose=True
    )

    # 3. You can pass a string directly! No need to construct a complex messages list.
    prompt = "Why is the sky blue? Answer in one short sentence."
    
    print(f"Prompt: {prompt}\n")
    print("Sending request (with auto-routing and smart retries)...")
    
    response = client.chat(prompt)
    
    print("\n--- Response ---")
    if response:
        print(response)
    else:
        print("Failed to get a response from any free model.")

if __name__ == "__main__":
    main()
