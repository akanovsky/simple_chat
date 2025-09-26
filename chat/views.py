import requests
import json
import re
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

# Konfigurace Ollama z nastavení
OLLAMA_HOST = getattr(settings, 'OLLAMA_HOST', 'http://localhost:11434')
OLLAMA_MODEL = getattr(settings, 'OLLAMA_MODEL', 'llama3')


def format_code_response(response_text):
    """Zlepší formátování kódu v odpovědi"""

    # Odstraní nadbytečné mezery na začátku a konci
    response_text = response_text.strip()
    response_text = re.sub(r'<think>.*?</think>', '', response_text, flags=re.DOTALL | re.IGNORECASE)
    # Zlepší formátování Python kódu
    # Najde bloky kódu mezi ```python a ```
    def format_python_code(match):
        code_block = match.group(1)
        # Odstraní nadbytečné mezery na začátku řádků
        lines = code_block.split('\n')
        # Odstraní prázdné řádky na začátku a konci
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()

        if lines:
            # Najde minimální odsazení (kromě prázdných řádků)
            indents = [len(line) - len(line.lstrip()) for line in lines if line.strip()]
            if indents:
                min_indent = min(indents)
                # Odstraní minimální odsazení ze všech řádků
                lines = [line[min_indent:] if line.strip() else line for line in lines]

        formatted_code = '\n'.join(lines)
        return f'<pre><code class="language-python">{formatted_code}</code></pre>'

    # Najde bloky kódu a naformátuje je
    response_text = re.sub(r'```python\s*(.*?)\s*```', format_python_code, response_text, flags=re.DOTALL)

    # Formátuje i obecné bloky kódu
    response_text = re.sub(r'```(\w+)?\s*(.*?)\s*```',
                           r'<pre><code class="language-\1">\2</code></pre>',
                           response_text, flags=re.DOTALL)

    # Nahradí jednoduché `kód` za <code>
    response_text = re.sub(r'`([^`]+)`', r'<code>\1</code>', response_text)

    # Převede nové řádky na <br> pro lepší zobrazení
    response_text = response_text.replace('\n', '<br>')

    return response_text


def index(request):
    """Úvodní stránka"""
    context = {
        'ollama_host': OLLAMA_HOST,
        'ollama_model': OLLAMA_MODEL
    }
    return render(request, 'chat/index.html', context)


def chat(request):
    """Chatovací stránka"""
    context = {
        'ollama_host': OLLAMA_HOST,
        'ollama_model': OLLAMA_MODEL
    }
    return render(request, 'chat/index.html', context)


@csrf_exempt
@require_http_methods(["POST"])
def chat_api(request):
    """API endpoint pro komunikaci s Ollama"""
    try:
        # Získání dat z POST requestu
        data = json.loads(request.body)
        user_message = data.get('message', '')

        if not user_message:
            return JsonResponse({'error': 'Zpráva je povinná'}, status=400)

        # Vylepšíme prompt pro lepší formátování
        enhanced_prompt = f"""{user_message}

Prosím:
1. Pokud odpovídáš kódem, použij formát ```python pro Python kód
2. Strukturovaně formátuj kód s správným odsazením
3. Použij jasná vysvětlení mezi bloky kódu
4. Komentuj důležité části kódu
5. Neuváděj, jak přemýšlíš
"""

        # Příprava payloadu pro Ollama API
        payload = {
            "model": OLLAMA_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": enhanced_prompt
                }
            ],
            "stream": False
        }
        print('Payload:', payload)
        # Volání Ollama API
        try:
            response = requests.post(
                f"{OLLAMA_HOST}/api/chat",
                json=payload,
                timeout=60
            )
            print('Raw response text:', response.text)
            print('Response:', response.json())

            # Zpracování odpovědi
            if response.status_code == 200:
                response_data = response.json()
                ai_message = response_data.get("message", {}).get("content", "")

                if ai_message:
                    # Naformátujeme odpověď
                    formatted_message = format_code_response(ai_message)

                    return JsonResponse({
                        'success': True,
                        'response': formatted_message,
                        'raw_response': ai_message  # Pro ladění
                    })
                else:
                    return JsonResponse({
                        'success': False,
                        'error': 'Prázdná odpověď od AI modelu'
                    })
            else:
                return JsonResponse({
                    'success': False,
                    'error': f'Chyba Ollama API: {response.status_code} - {response.text}'
                })

        except requests.exceptions.ConnectionError:
            return JsonResponse({
                'success': False,
                'error': f'Nelze se připojit k Ollama serveru na {OLLAMA_HOST}'
            })
        except requests.exceptions.Timeout:
            return JsonResponse({
                'success': False,
                'error': 'Vypršel časový limit při komunikaci s Ollama serverem'
            })
        except Exception as e:
            logger.error(f"Chyba při volání Ollama API: {str(e)}")
            return JsonResponse({
                'success': False,
                'error': f'Chyba při komunikaci s Ollama: {str(e)}'
            })

    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Neplatný JSON'}, status=400)
    except Exception as e:
        logger.error(f"Obecná chyba v chat_api: {str(e)}")
        return JsonResponse({'success': False, 'error': 'Interní chyba serveru'}, status=500)