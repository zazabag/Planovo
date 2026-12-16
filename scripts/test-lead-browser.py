import os, subprocess, threading, sys
from pathlib import Path
sys.path.insert(0,str(Path("deploy/planovo-external/lead").resolve()))
import lead
sent=[]
lead.tg=lambda method,payload,timeout:sent.append(payload['text'])
server=lead.ThreadingHTTPServer(("127.0.0.1",0),lead.Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
 run = subprocess.run(['node','--input-type=commonjs','-e',r"""
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('fs');
(async()=>{
 const b=await chromium.launch();
 try{
 for(const width of [390,1440]){
 let page=await b.newPage({viewport:{width,height:820}});
 let errors=[];page.on('pageerror',err=>errors.push(err.message));
 page.setDefaultTimeout(5000);
 await page.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  if(url.hostname!=='planovo.pro')return r.abort();
  if(url.pathname.startsWith('/lead')){
   let h={'Origin':'https://planovo.pro','Content-Type':'application/json','X-Planovo-Form':req.headers()['x-planovo-form']||'','X-Forwarded-For':width===390?'192.0.2.1':'192.0.2.2'};
   let res=await fetch('http://127.0.0.1:'+process.env.TEST_LEAD_PORT+url.pathname,{method:req.method(),headers:h,body:req.postData()});
   return r.fulfill({status:res.status,contentType:'application/json',body:await res.text()})
  }
  let path='site'+(url.pathname==='/'?'/index.html':url.pathname);
  return fs.existsSync(path)?r.fulfill({path}):r.abort();
 });
 await page.goto('https://planovo.pro/?utm_source=organic&utm_medium=referral&utm_campaign=demo&token=private#svyaz',{referer:'https://search.example.org/private'});
 let form=page.locator('[data-lead-form]'),status=form.locator('[data-lead-status]');
 await form.locator('[name=name]').fill('Тест '+width);
 await form.locator('[name=contact]').fill('test@example.org');
 await form.locator('[name=message]').fill('Если не отвечу напишите мне в ватсапп 70000000000');
 await form.locator('[name=consent]').check();
 await form.locator('button[type=submit]').click();
 await page.getByText('Укажите учебное заведение',{exact:false}).waitFor();
 assert.equal(await form.locator('[name=contact]').inputValue(),'test@example.org');
 await form.locator('[name=organization]').fill('Колледж');
 await form.locator('button[type=submit]').click();
 await page.getByText('Заявка отправлена.',{exact:false}).waitFor();
 assert.equal(await form.locator('[name=contact]').inputValue(),'');
 assert.deepEqual(errors,[]); console.log('OK',width);await page.close();
 }
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
"""],env={**os.environ,"TEST_LEAD_PORT":str(server.server_port)},check=False)
 run.check_returncode()
 assert len(sent)==2
 assert all("search.example.org" in x and "organic" in x and "private" not in x for x in sent)
finally:
 server.shutdown()
 server.server_close()
