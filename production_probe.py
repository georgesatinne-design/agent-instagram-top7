"""Read-only live verification, never creates a Buffer post.
Archives of public source HTML for debugging incomplete extraction; Buffer
diagnostics are aggregate only. No secret, post text, or identifiers in artifacts.
"""
import json,sys,datetime as dt
from pathlib import Path
import requests
from manga_sources_hebdo import (get_html,ACTUALITTE_INDEX,BEDE,latest_article_urls,parse_top200,pub_date,_period_for_article,source_report)
from comics_sources_periodiques import collect_one,fetch,MDCU_LISTINGS,article_urls,parse_mdcu_article
from anecdotes_auto.buffer import Buffer,BufferError,BufferRateLimit
from audit_buffer import report
from bs4 import BeautifulSoup
from manga_sources_hebdo import _card_text_after_heading,_card_identifiers,norm
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
def main(out):
    out.mkdir(parents=True,exist_ok=True);results={}
    try:
        index=get_html(ACTUALITTE_INDEX);bede=get_html(BEDE)
        urls=latest_article_urls(index)
        (out/'bede.html').write_text(bede,encoding='utf8')
        diagnostics=[]
        for i,url in enumerate(urls[:3]):
            try:
                html=get_html(url);(out/f'actualitte-{i}.html').write_text(html,encoding='utf8')
                soup=BeautifulSoup(html,'html.parser')
                cards=[]
                for h in soup.find_all(['h2','h3']):
                    block=_card_text_after_heading(h)
                    if 'edistat' in norm(block):cards.append({'title':h.get_text(' ',strip=True),'eans':_card_identifiers(h,block),'excerpt':block[:250]})
                write(out/f'actualitte-{i}-cards.json',cards)
                try:
                    data,evidence=source_report(html,bede,source_url=url)
                    write(out/'manga-source.json',{'data':data,'evidence':evidence})
                    diagnostics.append({'url':url,'status':'SOURCE_OK','count':len(parse_top200(html)),'period':data['fin_ventes']});break
                except ValueError as exc:diagnostics.append({'url':url,'error':str(exc)})
            except (ValueError,requests.RequestException) as exc:diagnostics.append({'url':url,'error':str(exc)})
        results['manga']=diagnostics
    except Exception as exc:results['manga']={'error':type(exc).__name__+': '+str(exc)[:300]}
    for cadence in ('HEBDO','MENSUEL'):
        try:
            d,e=collect_one(cadence);write(out/('comics-'+cadence+'.json'),{'data':d,'evidence':e});results['comics_'+cadence]={'status':'SOURCE_OK','edition':d['edition']}
        except Exception as exc:results['comics_'+cadence]={'error':type(exc).__name__+': '+str(exc)[:1500]}
    from buffer_budget import INITIAL_UNTIL
    import time
    if time.time()<INITIAL_UNTIL:
        results['buffer']={'status':'COOLDOWN_CONFIRMED','retry_after_utc':dt.datetime.fromtimestamp(INITIAL_UNTIL,dt.timezone.utc).isoformat(),'live_query':False}
        write(out/'report.json',results);print(json.dumps(results,ensure_ascii=False));return
    try:results['buffer']=report(Buffer().list_scheduled())
    except Exception as exc:
        # Don't expose private API error text. Classify known schema and connection errors.
        s=str(exc).lower()
        results['buffer']={'error':type(exc).__name__,'reason':next((label for key,label in [('429','RATE_LIMIT'),('organisation','ORG'),('pagination','PAGINATION'),('incomplète','INCOMPLETE_POST'),('graphql erreur','GRAPHQL'),('absent','CONFIGURATION'),('illisible','RESPONSE')] if key in s),'UNKNOWN')}
        if isinstance(exc,BufferRateLimit):results['buffer'].update(window=exc.window,retry_after_seconds=exc.retry_after)
        if isinstance(exc,requests.HTTPError) and exc.response is not None:results['buffer']['http_status']=exc.response.status_code
    write(out/'report.json',results);print(json.dumps(results,ensure_ascii=False))
if __name__=='__main__':main(Path(sys.argv[1]))
