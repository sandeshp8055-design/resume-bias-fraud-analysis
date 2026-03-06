import requests
import os
import json


class LLMService:

    def __init__(self):

        self.api_key = os.getenv("OPENROUTER_API_KEY")

        print("OPENROUTER KEY LOADED:", bool(self.api_key))

        self.url = "https://openrouter.ai/api/v1/chat/completions"

        self.model = "openai/gpt-4o-mini"


    def analyze_resume(self, resume_text, job_description):
        print("===== LLM ANALYSIS STARTED =====")
        print("Resume Length:", len(resume_text))
        print("Job Description:", job_description)

        prompt = f"""
You are an AI resume screening engine.

Analyze the resume for the given job description.

Return JSON with fields:

anonymized_text
pii_detected
overall_score
skill_relevance_score
experience_score
education_score
keyword_match_score

Resume:
{resume_text}

Job Description:
{job_description}
"""

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are an AI resume analysis engine."},
                {"role": "user", "content": prompt}
            ]
        }

        response = requests.post(self.url, headers=headers, json=payload)

        print("OpenRouter status:", response.status_code)
        print("OpenRouter response:", response.text[:500])

        if response.status_code != 200:
            raise Exception("OpenRouter API error")

        result = response.json()

        content = result["choices"][0]["message"]["content"]

        try:
            return json.loads(content)
        except Exception:
            return {
                "anonymized_text": resume_text,
                "pii_detected": {},
                "overall_score": 0,
                "skill_relevance_score": 0,
                "experience_score": 0,
                "education_score": 0,
                "keyword_match_score": 0
            }