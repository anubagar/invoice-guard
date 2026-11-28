import time
from google import genai
from google.genai import errors

client = genai.Client()

MODELS = ["gemini-3.5-flash", "PUT-ANOTHER-MODEL-NAME-HERE"]

def ask(prompt):
    for model in MODELS:
        for attempt in range(4):
            try:
                r = client.models.generate_content(model=model, contents=prompt)
                return model, r.text
            except errors.ServerError as e:
                wait = 2 ** attempt * 3
                print(f"{model} busy (attempt {attempt + 1}), waiting {wait}s")
                time.sleep(wait)
    raise RuntimeError("All models busy, try again later")

model, text = ask("Say hello")
print(model, "->", text)