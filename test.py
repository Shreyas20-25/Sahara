import requests

api_key = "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"
url = "https://api.groq.com/openai/v1/models"
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}
resp = requests.get(url, headers=headers)
print(resp.json())
