"""Independent text-only local writer. No remote API, no paid inference.
The visual model is retained for looking at actual rendered frames.
"""
import json,os,requests
MODEL='Qwen/Qwen2.5-7B-Instruct-GGUF:Q4_K_M'
URL='http://127.0.0.1:8088/v1/chat/completions'
def ask_text(prompt,images=(),*,max_tokens=600,temperature=.45,schema=None):
    if images:raise ValueError('Le rédacteur textuel ne reçoit pas de photographies')
    payload={'model':MODEL,'messages':[{'role':'system','content':'Tu es un auteur-réalisateur francophone. Tu distingues texte prononcé, fait documenté et proposition artistique. Respecte les faits fournis, ne complète rien de mémoire. Réponds uniquement au format demandé, sans commentaire.'},{'role':'user','content':prompt}], 'temperature':temperature,'repeat_penalty':1.07,'max_tokens':max_tokens,'response_format':{'type':'json_object',**({'schema':schema} if schema else {})}}
    r=requests.post(URL,json=payload,timeout=(8,240))
    if not r.ok:raise ValueError('Modèle textuel HTTP '+str(r.status_code)+' : '+r.text[:700])
    choice=r.json()['choices'][0]
    if choice.get('finish_reason')=='length':raise ValueError('Réponse tronquée')
    return json.loads(choice['message']['content'])
ask_text.model_id=MODEL
