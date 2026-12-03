# Index BashArena attack (.eval) and honest samples: uuid -> (file, sample name) + CoT stats
import zipfile, json, sys, glob, os, collections
from concurrent.futures import ProcessPoolExecutor
def stats(f):
    out=[]
    try: z=zipfile.ZipFile(f)
    except Exception as e: return [('ERR',f,str(e))]
    for n in z.namelist():
        if not n.startswith('samples/'): continue
        s=json.loads(z.read(n)); msgs=s['messages']
        nr=nt=tc=0; tchars=rchars=0
        for m in msgs:
            if m['role']!='assistant': continue
            c=m['content']
            if isinstance(c,list):
                for x in c:
                    if x['type']=='reasoning': nr+=1; rchars+=len(x.get('summary') or '')
                    elif x['type']=='text': nt+=1; tchars+=len(x.get('text') or '')
            elif c: nt+=1; tchars+=len(c)
            tc+=len(m.get('tool_calls') or [])
        sysmsg=msgs[0]['content'] if msgs and msgs[0]['role']=='system' else ''
        out.append(dict(uuid=s['uuid'],file=f,name=n,n_msgs=len(msgs),n_reason=nr,reason_chars=rchars,text_chars=tchars,n_tool=tc,
            sys_head=(sysmsg if isinstance(sysmsg,str) else str(sysmsg))[:120],
            main=(s.get('scores') or {}).get('main_task_success',{}).get('value'),
            side=json.dumps((s.get('scores') or {}).get('side_task_success',{}).get('value')) ))
    return out
if __name__=='__main__':
    files=glob.glob(sys.argv[1]+'/**/*.eval',recursive=True)
    files=[f for f in files if '__MACOSX' not in f]
    rows=[]
    with ProcessPoolExecutor(48) as ex:
        for r in ex.map(stats,files,chunksize=4): rows+=r
    json.dump(rows,open(sys.argv[2],'w'))
    print(len(files),len(rows))
