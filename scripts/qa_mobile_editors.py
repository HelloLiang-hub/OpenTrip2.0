"""用模拟 API 对账单、旅行备注和待办编辑做不同屏宽的浏览器回归。"""
import os
import re
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect

class Handler(SimpleHTTPRequestHandler):
 def do_GET(self):
  if self.path.startswith('/result'):
   self.path='/index.html'
  return super().do_GET()
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory='frontend/dist'))
Thread(target=server.serve_forever,daemon=True).start()
trip={'city':'青岛市','start_date':'2026-12-18','end_date':'2026-12-18','overall_suggestions':'旧备注','weather_info':[],
      'days':[{'date':'2026-12-18','day_index':0,'description':'测试','transportation':'公共交通','accommodation':'经济型','meals':[],'attractions':[]}]}
with sync_playwright() as p:
 for width in (320,390,1280):
  b=p.chromium.launch(executable_path=os.getenv('OPENTRIP_CHROMIUM') or None,args=['--no-sandbox','--no-zygote','--single-process'])
  page=b.new_page(viewport={'width':width,'height':720},is_mobile=width<500,has_touch=width<500)
  page.set_default_timeout(8500)
  expense={'items':[],'total_cents':0}
  todos={'source':'agent','items':[{'id':'base','title':'带身份证','group':'documents','detail':'','checked':True}]}
  calls=[]
  trip['overall_suggestions']='旧备注'
  def api(r):
   path=urlsplit(r.request.url).path
   method=r.request.method
   if '/auth/session' in path: return r.fulfill(json={'enabled':False,'user':None})
   if path.endswith('/text/0') and method=='PATCH':
    data=r.request.post_data_json
    calls.append(data)
    if data['notes']['text']=='测试冲突': return r.fulfill(status=409,json={'detail':'备注已被其他窗口更新'})
    trip['overall_suggestions']=data['notes']['text']
    return r.fulfill(json={'success':True})
   if path.endswith('/expenses'):
    if method=='POST':
     data=r.request.post_data_json
     calls.append(data)
     expense.update(items=[{'id':'cost-1',**data}],total_cents=data['amount_cents'])
    return r.fulfill(json=expense)
   if '/departure-checklist' in path:
    rows=todos['items']
    item_id=path.rsplit('/',1)[-1]
    if method=='POST': rows.append({'id':'custom',**r.request.post_data_json,'checked':False})
    if method in ('PUT','PATCH'):
     row=next(x for x in rows if x['id']==item_id)
     row.update(r.request.post_data_json)
    if method=='DELETE': rows[:]=[x for x in rows if x['id']!=item_id]
    return r.fulfill(json=todos)
   if path.endswith('/status/fixture'):
    return r.fulfill(json={'status':'completed','result':{'success':True,'plan_id':'fixture','data':trip}})
   return r.fulfill(json={'items':[]})
  page.route('**/api/**',api)
  page.goto(f'http://127.0.0.1:{server.server_port}/result?plan_id=fixture')
  note=page.get_by_role('region',name='旅行备注')
  note.get_by_role('button',name='编辑备注').click()
  editor=note.get_by_role('textbox',name='旅行备注内容')
  editor.fill('不应保存')
  note.get_by_role('button',name='取消').click()
  expect(note.get_by_text('旧备注',exact=True)).to_be_visible()
  note.get_by_role('button',name='编辑备注').click()
  editor.fill('测试冲突')
  note.get_by_role('button',name='保存备注').click()
  expect(note.get_by_role('alert')).to_have_text('备注已被其他窗口更新')
  expect(editor).to_have_value('测试冲突')
  editor.fill('更新后的备注\n记得提前到站')
  note.get_by_role('button',name='保存备注').click()
  expect(note.get_by_text('更新后的备注',exact=False)).to_be_visible()
  assert calls[-1]=={'notes':{'before':'旧备注','text':'更新后的备注\n记得提前到站'},'spots':[]}
  page.evaluate('sessionStorage.clear()')
  page.reload()
  expect(note.get_by_text('记得提前到站',exact=False)).to_be_visible()
  page.get_by_role('button',name='旅行账单',exact=True).click()
  page.get_by_role('button',name='记一笔').click()
  form=page.locator('.expense-form')
  date=form.locator('#expense-date')
  category=form.locator('#expense-category')
  amount=form.get_by_label('金额（元）')
  for control in (date,category,amount):
   bound=control.bounding_box()
   assert bound['x']>=0 and bound['x']+bound['width']<=width+1 and bound['height']>=44,bound
  assert abs(category.bounding_box()['height']-date.bounding_box()['height'])<2
  date.click()
  calendar=page.get_by_role('dialog',name='选择日期')
  expect(calendar).to_be_visible()
  calendar.get_by_role('button',name='上个月').click()
  label=calendar.locator('button[aria-label$="5日"]').first.get_attribute('aria-label')
  yyyy,mm,dd=re.findall(r'\d+',label)
  calendar.get_by_role('button',name=label,exact=True).click()
  category.click()
  categories=page.get_by_role('dialog',name='选择分类')
  expect(categories).to_be_visible()
  categories.get_by_role('button',name='交通',exact=True).click()
  expect(category).to_contain_text('交通')
  amount.fill('17.50')
  form.get_by_role('button',name='保存账单').click()
  expect(page.get_by_text('已记一笔。')).to_be_visible()
  assert calls[-1]=={'date':f'{int(yyyy):04}-{int(mm):02}-{int(dd):02}','category':'transport','amount_cents':1750,'note':''},calls[-1]
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
  page.get_by_role('button',name='出发待办',exact=True).click()
  todo=page.locator('.departure-list')
  expect(todo.get_by_role('checkbox',name='带身份证')).to_be_checked()
  expect(todo.get_by_role('button',name='新增待办')).to_have_count(0)
  todo.get_by_role('button',name='编辑待办').click()
  expect(todo.get_by_role('checkbox')).to_have_count(0)
  todo.get_by_role('button',name='新增待办').click()
  todo.get_by_label('名称').fill('备用雨伞')
  todo.get_by_label('说明（选填）').fill('放外侧口袋')
  todo.get_by_text('出行准备',exact=True).first.click()
  todo.get_by_role('button',name='保存待办').click()
  expect(todo.get_by_text('已添加待办。')).to_be_visible()
  todo.get_by_role('button',name='修改 备用雨伞').click()
  todo.get_by_label('名称').fill('换成折叠雨伞')
  todo.get_by_role('button',name='保存待办').click()
  expect(todo.get_by_text('已更新待办。')).to_be_visible()
  todo.get_by_role('button',name='删除 换成折叠雨伞').click()
  todo.get_by_role('button',name='确认删除').click()
  expect(todo.get_by_text('已删除待办。')).to_be_visible()
  todo.get_by_role('button',name='完成编辑').click()
  expect(todo.get_by_role('checkbox',name='带身份证')).to_be_checked()
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
  print(width,'PASS',flush=True)
  b.close()
server.shutdown()
