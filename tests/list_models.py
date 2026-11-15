from groq import Groq

from config import GROQ_API_KEY

for m in sorted(Groq(api_key=GROQ_API_KEY).models.list().data, key=lambda m: m.id):
    print(m.id)