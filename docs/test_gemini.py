import os
from google import genai

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
response = client.models.generate_content(
    model="gemini-3.8-flash",
    contents="2 + 2 किती? एका ओळीत उत्तर दे."
)
print(response.text)