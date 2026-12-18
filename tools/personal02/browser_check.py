"""Synthetic Chrome acceptance; never reads an existing browser profile."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def run(url,credentials,output,chrome):
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    accounts=json.loads(Path(credentials).read_text())
    checks={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=chrome,headless=True)
        a=browser.new_context(viewport={'width':360,'height':800})
        page=a.new_page();page.goto(url)
        page.locator('#username').fill('fictional_a');page.locator('#password').fill(accounts['fictional_a']);page.locator('#login').click()
        page.locator('#workspace').wait_for(state='visible')
        page.locator('#message').fill('Хочу к субботе починить велосипед. На ремонт могу потратить не более 1000 рублей.')
        page.get_by_role('button',name='Составить план',exact=True).click()
        page.locator('#preview').wait_for(state='visible')
        initial_count=page.locator('#cases article').count()
        checks['no_case_before_confirmation']=initial_count==0
        checks['unknown_not_fabricated']='UNKNOWN' in page.locator('#guide').inner_text()
        page.screenshot(path=str(out/'mobile-preview.png'),full_page=True)
        page.locator('#confirm').dblclick()
        page.locator('#cases article').wait_for(state='visible')
        checks['one_plan_after_double_click']=page.locator('#cases article').count()==1
        checks['exact_source']='Хочу к субботе починить велосипед.' in page.locator('#cases').inner_text()
        page.reload();page.locator('#cases article').wait_for(state='visible')
        checks['reload_retains_plan']=True
        checks['no_horizontal_overflow']=page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(out/'mobile-today.png'),full_page=True)
        page.set_viewport_size({'width':1280,'height':900});page.screenshot(path=str(out/'desktop-today.png'),full_page=True)
        page.once('dialog',lambda d:d.accept('Велосипед починен; оцениваю результат как полезный'))
        page.get_by_role('button',name='Подтвердить результат',exact=True).click()
        page.locator('#resultFields').wait_for(state='visible')
        page.locator('#editEconomics').click();expect(page.locator('#part')).to_be_enabled()
        for name,value in [('alternative','3000'),('alternativeSource','fictional-quote'),('budget','1000'),('budgetSource','fictional-allocation'),('part','400'),('partSource','fictional-part'),('modelCost','20'),('modelSource','fictional-model'),('minutes','40')]:
            page.locator('#'+name).fill(value)
        page.locator('#allExpenses').check();page.locator('#calculate').click()
        expect(page.locator('#resultEstimate')).to_contain_text('2580')
        page.locator('#confirm').click()
        expect(page.locator('#cases')).to_contain_text('Результат выполненного дела')
        original=page.request.get(url+'api/today').json()['cases'][0]['economics']
        checks['sourced_result_420_2580_580']=all(original[k]==v and page.locator(f'[data-field="{k}"]').inner_text()==v for k,v in {'expenses':'420','estimated_saving':'2580','budget_remaining':'580'}.items())
        page.screenshot(path=str(out/'desktop-result.png'),full_page=True)
        page.once('dialog',lambda d:d.accept('Исправление: результат проверен повторно'))
        page.get_by_role('button',name='Исправить',exact=True).click()
        page.locator('#preview').wait_for(state='visible');page.locator('#confirm').click()
        expect(page.locator('#cases')).to_contain_text('Исправление: результат проверен повторно')
        checks['text_correction_keeps_economics']=page.request.get(url+'api/today').json()['cases'][0]['economics']==original
        checks['corrected_source_visible']='Источник: реплика №' in page.locator('#cases').inner_text()
        page.locator('#message').fill('SYNTHETIC_DIARY_BROWSER_ABC')
        page.get_by_role('button',name='Оставить в дневнике',exact=True).click()
        page.locator('#preview').wait_for(state='visible');page.locator('#confirm').click()
        expect(page.get_by_role('heading',name='Личный дневник',exact=True)).to_be_visible()
        checks['diary_has_separate_view']='SYNTHETIC_DIARY_BROWSER_ABC' in page.locator('#cases').inner_text()
        page.set_viewport_size({'width':360,'height':800});page.screenshot(path=str(out/'mobile-diary.png'),full_page=True)
        b=browser.new_context();other=b.new_page();other.goto(url)
        other.locator('#username').fill('fictional_b');other.locator('#password').fill(accounts['fictional_b']);other.locator('#login').click();other.locator('#workspace').wait_for(state='visible')
        checks['other_user_has_no_case']=other.locator('#cases article').count()==0
        checks['other_user_network_has_no_case']=other.request.get(url+'api/today').json()['cases']==[]
        page.locator('#message').fill('не запоминай SYNTHETIC_BROWSER_NO_STORE_52')
        page.get_by_role('button',name='Оставить в дневнике',exact=True).click()
        expect(page.locator('#status')).to_contain_text('Не сохраняю')
        checks['refusal_clears_input']=page.locator('#message').input_value()==''
        checks['refusal_not_in_readmodel']='SYNTHETIC_BROWSER_NO_STORE_52' not in json.dumps(page.request.get(url+'api/today').json())
        browser.close()
    result={'format':'personal02-browser-1','scope':'LOCAL_SYNTHETIC_CHROME_EMULATION_NOT_PHYSICAL_PHONE','checks':checks,'status':'PASS' if all(checks.values()) else 'FAIL'}
    (out/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    if not all(checks.values()):raise SystemExit(1)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--credentials',required=True);p.add_argument('--output',required=True);p.add_argument('--chrome',required=True);a=p.parse_args();run(a.url,a.credentials,a.output,a.chrome)
