"""Build a reproducible report only from measured evaluation/test evidence."""
import importlib.metadata
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from reportlab.graphics.shapes import Drawing,Line,Polygon,Rect,String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle,getSampleStyleSheet
from reportlab.platypus import PageBreak,Paragraph,SimpleDocTemplate,Spacer,Table,TableStyle

from src.formatter import display

NAVY=colors.HexColor('#16324F')
TEAL=colors.HexColor('#087F8C')
PALE=colors.HexColor('#EFF5F8')
GRAY=colors.HexColor('#506172')
WIDTH=A4[0]-96
STYLES=getSampleStyleSheet()
STYLES.add(ParagraphStyle(name='TitleBI',fontName='Helvetica-Bold',fontSize=25,leading=29,textColor=NAVY,spaceAfter=10))
STYLES.add(ParagraphStyle(name='HeadingBI',fontName='Helvetica-Bold',fontSize=14,leading=18,textColor=NAVY,spaceBefore=10,spaceAfter=7))
STYLES.add(ParagraphStyle(name='QuestionBI',fontName='Helvetica-Bold',fontSize=11,leading=14,textColor=TEAL,spaceBefore=12,spaceAfter=5,keepWithNext=True))
STYLES.add(ParagraphStyle(name='BodyBI',fontName='Helvetica',fontSize=9,leading=12,spaceAfter=6,textColor=NAVY))
STYLES.add(ParagraphStyle(name='SmallBI',fontName='Helvetica',fontSize=7.8,leading=10.2,spaceAfter=4,textColor=GRAY))
STYLES.add(ParagraphStyle(name='CellBI',fontName='Helvetica',fontSize=8,leading=10,textColor=NAVY))
STYLES.add(ParagraphStyle(name='HeaderCellBI',fontName='Helvetica-Bold',fontSize=8,leading=10,textColor=colors.white))
STYLES.add(ParagraphStyle(name='CodeBI',fontName='Courier',fontSize=7.1,leading=9,spaceAfter=6,wordWrap='CJK',textColor=NAVY))


def para(text,style='BodyBI'):
    return Paragraph(escape(str(text)).replace('\n','<br/>'),STYLES[style])


def table(headers,rows,weights=None):
    weights=weights or [1]*len(headers)
    widths=[WIDTH*w/sum(weights) for w in weights]
    body=[[para(value,'HeaderCellBI') for value in headers]]
    body += [[para(value,'CellBI') for value in row] for row in rows]
    result=Table(body,colWidths=widths,repeatRows=1,hAlign='LEFT')
    result.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,PALE]),
        ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),
        ('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),4),
        ('BOTTOMPADDING',(0,0),(-1,-1),4),('LINEBELOW',(0,0),(-1,0),0.7,TEAL),
    ]))
    return result


def workflow():
    drawing=Drawing(WIDTH,90)
    labels=[('Prepare','dates + schema'),('Interpret','typed metrics'),('Compile','Python SQL'),('Validate','AST + policy'),('Execute','read-only views'),('Format','actual values')]
    gap=10
    size=(WIDTH-gap*(len(labels)-1))/len(labels)
    for i,(title,subtitle) in enumerate(labels):
        x=i*(size+gap)
        drawing.add(Rect(x,36,size,43,rx=4,ry=4,fillColor=PALE,strokeColor=TEAL,strokeWidth=0.7))
        drawing.add(String(x+size/2,61,title,fontName='Helvetica-Bold',fontSize=9,textAnchor='middle',fillColor=NAVY))
        drawing.add(String(x+size/2,46,subtitle,fontName='Helvetica',fontSize=6.8,textAnchor='middle',fillColor=NAVY))
        if i<len(labels)-1:
            drawing.add(Line(x+size,57,x+size+gap-2,57,strokeColor=TEAL))
            drawing.add(Polygon([x+size+gap-2,57,x+size+gap-5,60,x+size+gap-5,54],fillColor=TEAL,strokeColor=TEAL))
    left=size+gap+size/2
    right=4*(size+gap)+size/2
    drawing.add(Line(right,36,right,18,strokeColor=TEAL))
    drawing.add(Line(right,18,left,18,strokeColor=TEAL))
    drawing.add(Line(left,18,left,34,strokeColor=TEAL))
    drawing.add(Polygon([left,35,left-3,31,left+3,31],fillColor=TEAL,strokeColor=TEAL))
    drawing.add(String((left+right)/2,4,'At most two repairs; fixed sanitised feedback',fontName='Helvetica',fontSize=7.5,textAnchor='middle',fillColor=GRAY))
    return drawing


def read_evidence():
    main=json.loads((ROOT/'evaluation/qwen_results.json').read_text(encoding='utf-8'))
    if len(main['cases']) != 20:
        raise ValueError('Finish the complete 20-question live evaluation before building the report.')
    if not main['model_configured']:
        raise ValueError('The submission report requires actual configured-model evidence.')
    modified=json.loads((ROOT/'evaluation/qwen_modified_results.json').read_text(encoding='utf-8'))
    if len(modified['cases']) != 10 or not modified['model_configured']:
        raise ValueError('Finish the live changed-data/reference-date evaluation before building the report.')
    xml=ET.parse(ROOT/'evaluation/test_results.xml')
    cases=xml.findall('.//testcase')
    groups=Counter(case.attrib.get('classname','').split('.')[-1] for case in cases)
    failures=sum(case.find('failure') is not None or case.find('error') is not None for case in cases)
    skipped=sum(case.find('skipped') is not None for case in cases)
    duration=sum(float(case.attrib.get('time','0')) for case in cases)
    tests={'tests':len(cases),'failures':failures,'skipped':skipped,'passed':len(cases)-failures-skipped,
           'summed_test_duration_seconds':round(duration,3),'groups':dict(groups)}
    versions={name:importlib.metadata.version(name) for name in ('duckdb','sqlglot','pydantic','langgraph','openai','pytest','reportlab','pymupdf')}
    summary={'automated_tests':tests,'main_evaluation':main['summary'],'modified_evaluation':modified['summary'],
             'versions':versions,'model_configured':main['model_configured']}
    (ROOT/'evaluation/verification_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return main,modified,tests,versions


LABELS={'month':'Month','approved_amount_sgd':'Approved SGD','unavailable_amount_count':'Missing',
        'average_claim_sgd':'Avg SGD','country':'Country','provider_id':'ID','provider':'Provider',
        'claim_amount_sgd':'Amount SGD','ranking_available':'Rank valid','type_code':'Type',
        'provider_type':'Provider type','providers':'Providers','diagnosis_code':'ICD',
        'diagnosis':'Diagnosis','claims':'Claims','specialty':'Specialty','visits':'Visits',
        'approved_claims':'Approved claims','rejected_claims':'Rejected claims'}
WEIGHTS={'provider':3,'diagnosis':4,'month':1.25,'country':1,'provider_id':1,
         'unavailable_amount_count':1.3,'ranking_available':1,'claim_amount_sgd':1.3,
         'diagnosis_code':0.8,'claims':0.8}


def reference_table(case):
    reference=case.get('reference_result')
    if not reference:
        return []
    columns=reference['columns']
    rows=[]
    for row in reference['rows']:
        rows.append([str(value)[:7] if name=='month' and value else display(value,name) for name,value in zip(columns,row)])
    return [para('Independent reference benchmark (not an agent-generated answer):','SmallBI'),
            table([LABELS.get(name,name.replace('_',' ')) for name in columns],rows,[WEIGHTS.get(name,1.2) for name in columns]),
            Spacer(1,5),para(f"Reference SQL and full result: evaluation/results.json [{case['id']}]; template: evaluation/reference_queries.sql. Reference SQL execution: {reference['execution_time_ms']:,.3f} ms.",'SmallBI')]


def answer_blocks(answer):
    lines=answer.splitlines()
    result=[]
    current=[]
    def flush():
        if current:
            parsed=[[cell.strip().replace('\\|','|') for cell in re.split(r'(?<!\\)\|',line.strip())[1:-1]] for line in current]
            if len(parsed)>=2:
                parsed.pop(1)
                weights = [WEIGHTS.get(name.strip().replace(' ','_'),1.2) for name in parsed[0]]
                result.append(table(parsed[0],parsed[1:],weights))
            current.clear()
    for line in lines:
        if line.startswith('|'):
            current.append(line)
        else:
            flush()
            if line.strip():
                result.append(para(line))
    flush()
    return result


def question_block(case,benchmark=False):
    response=case['agent']
    blocks=[para(case['id']+' | '+case['question'],'QuestionBI'),para('Actual agent answer:','SmallBI')]
    # The shared scope suffix is documented once in the assumptions section.
    # Preserve the actual returned business answer without ten repeated footnotes.
    blocks += answer_blocks(response['answer'].split('\n\nScope:')[0])
    blocks += [para(f"Status: {response.get('status')} | Wall end-to-end: {case['cli_wall_time_ms']/1000:,.3f} s | SQL: {response.get('sql_execution_time_ms',0):,.3f} ms | Calls: {response.get('llm_calls',0)} | Repairs: {response.get('retry_count',0)}",'SmallBI'),
               para('Execution path: '+' -> '.join(response.get('execution_path',[])),'SmallBI'),
               para('Validation: '+case['outcome']+'; '+('result values compared with independently authored reference SQL.' if case.get('reference') else 'privacy refusal; no model call and no SQL.'),'SmallBI'),
               para('Actual SQL executed by agent:','SmallBI')]
    blocks += [para(sql,'CodeBI') for sql in response.get('sql',[])] or [para('[]  (No SQL executed.)','CodeBI')]
    if benchmark:
        blocks += reference_table(case)
    return blocks


def build():
    main,modified,tests,versions=read_evidence()
    public={case['id']:case for case in main['cases'] if case['category']=='public'}
    summary=main['summary']
    story=[]
    story += [para('TECHNICAL SUBMISSION / BACKEND ENGINEERING','SmallBI'),para('Claims BI Agent','TitleBI'),
              para('Reference date: '+main['as_of']+' | Reproducible implementation and measured evidence','SmallBI'),
              para('Executive summary','HeadingBI'),
              para('Built two JSON CLIs, one structured model planner, a composable Python SQL compiler, a shared deterministic safety boundary, canonical analytical views and a value-based evaluation harness. The model interprets the question; Python owns relative dates, joins, money/missingness and monthly grids. One model call is used on a straightforward successful path; numerical wording comes from actual results.'),
              para(f"Live evaluation: {summary['passed']}/{summary['sample_size']} questions passed the reference/contract checks, including {sum(c['outcome']=='pass' for c in public.values())}/10 public questions. All answers, SQL and timings in this report are actual CLI outcomes, using {main['model']} at the local Ollama endpoint."),
              para('Architecture and responsibilities','HeadingBI'),workflow(),Spacer(1,8),
              table(['Component','Responsibility'],[
                  ['Semantic context','Static safe schema, approved joins, metric/FX/date conventions. No data records in prompts.'],
                  ['Planner / LangGraph','Typed metrics, dimensions, status, period and rank. Two-node workflow; at most two SQL repairs.'],
                  ['SQL compiler','Composable templates, never question matching. Python dates, joins, quality and zero-filled grids.'],
                  ['SQL boundary','Positive AST/function/type lists, schema resolution, canonical emission and revalidation.'],
                  ['DuckDB factory','Read-only CLAIMS_DB; private columns absent from temporary canonical views.'],
                  ['Formatter / audit','Complete bounded scalar/table answers; actual SQL, event outcomes and perf_counter timings.'],
              ],[1.2,3.8]),Spacer(1,7),
              para('Security and observability','HeadingBI'),
              para('External access and extension auto-install/load are disabled; settings are verified and locked. Engine limits: 256 MB, one thread, no spill, 10-second interrupt. Output caps: 1,000 rows, 256 KiB and 4,096 characters per cell. SQL complexity is bounded. Diagnosis notes and doctor names cannot be retrieved, including in filters and aggregates. Privacy violations never enter repair.'),
              para('Both CLIs call the same validator, connection factory and executor. Proposed/rejected queries use fingerprints; failed attempts are distinct from successful SQL. Only fixed sanitised engine errors cross the boundary. Timings include CLI initialisation; framework tracing and persistent checkpoints are disabled.'),
              para('Technology: Python 3.12; DuckDB '+versions['duckdb']+', SQLGlot '+versions['sqlglot']+', LangGraph '+versions['langgraph']+', Pydantic '+versions['pydantic']+', OpenAI SDK '+versions['openai']+'. Exact tested dependencies: requirements.lock.','SmallBI'),PageBreak()]

    story += [para('Assumptions and validation','TitleBI'),
              para('Conventions: latest claim version known by the reference day; future visits/events hidden. Net status is voided > rejected > approved > pending. Approval/rejection periods use their event dates; ordinary activity uses visit_date. Last month/N months/quarter are completed calendar periods. Claimable amount is not verified payment; distinct claims proxy visits. Stored FX is assumed local units per SGD, so divide; incomplete monetary groups remain unavailable. Preserve Unknown dimensions, deduplicate diagnosis links and retain separate provider IDs. Full decisions and owner questions: ASSUMPTIONS.md.'),
              para('Measured verification','HeadingBI'),
              table(['Measure','Actual evidence'],[
                  ['Automated suite',f"{tests['passed']}/{tests['tests']} passed; {tests['failures']} failed; {tests['skipped']} skipped."],
                  ['Public CLI cases',f"{sum(c['outcome']=='pass' for c in public.values())}/10 passed; actual model-generated answers for analytical questions; Q10 is a deterministic refusal."],
                  ['Full evaluation',f"{summary['json_contract_passed']}/{summary['sample_size']} valid JSON; {summary['passed']} passed, {summary['failed']} failed. Categories: "+'; '.join(f"{name} {counts['pass']}/{sum(counts.values())}" for name,counts in summary['categories'].items())],
                  ['Changed data/date',f"{modified['summary']['passed']}/10 public cases passed on a synthetic same-schema database at {modified['as_of']}; changed amount 777. Separate measured live run."],
                  ['Wall latency',f"Median {summary['median_cli_wall_ms']/1000:,.3f} s; P95 {summary['p95_cli_wall_ms']/1000:,.3f} s; n={summary['sample_size']}, nearest-rank. Includes startup, model calls, errors and refusal. Local hardware-specific; not a throughput benchmark."],
                  ['Retries',f"{summary['retry_requests']}/{summary['sample_size']} requests used SQL repair. Maximum two repairs enforced and tested."],
              ],[1.1,3.9]),Spacer(1,7),
              para('Generalisation and methodology','HeadingBI'),
              para('Every case invokes the actual CLI. Independent reference SQL supplies expected values; comparison allows half-cent rounding, reordered columns/rows and extra columns, but requires reference quality indicators and complete answer figures. Public cases informed development. Seven paraphrases and three novel combinations provide limited extra coverage; this is not a blind benchmark.'),
              para('Hand-computed fixtures verify money, dates and joins at two amount variants and three dates, covering missing FX, duplicates, NULLs, orphans and a leap day. A separate real-model public run swaps CLAIMS_DB to a generated fixture (amount 777) and --as-of to 2024-03-31. Evidence: evaluation/qwen_modified_results.json. Baselines and unsuccessful raw-SQL probes remain separate.'),
              para('Models and AI usage','HeadingBI'),
              para('Qwen3 8B (8.2B, Q4_K_M) interprets structured analytics through local Ollama. Profile claims-qwen8b: temperature 0, 16,384-token context, 4,096-token output cap, JSON Schema, thinking disabled, 1,800-second timeout. This small open-weight model needs no paid key. Raw SQL attempts showed date/join/quality errors, so standard SQL rules moved to a composable Python compiler. Unusual analyses retain guarded SQL fallback; direct SQL mode is optional. Weights are unmodified. Python formats actual values without synthesis. Serving settings: evaluation/model_environment.json.'),
              para('Codex assisted code, reference queries, synthetic tests, documentation, evaluation review and PDF generation. This completion used GPT-6 through Codex; the earlier coding-session model identifier was not recorded. No fine-tuning or training on the supplied data was performed. No private reasoning is captured. Candidate manual review or owner approval is not claimed.'),
              para('Limits: financial/FX/status/version definitions need owner confirmation. SQL policy cannot prove analytical correctness. Production needs process isolation, concurrency limits and tenant/cohort controls. Local timings do not establish a service target.'),PageBreak()]

    story += [para('Public questions | counts and privacy','TitleBI'),
              para('Actual agent outcomes: evaluation/qwen_results.json. Returned business answers and executed SQL appear below; the shared scope suffix is stated in the assumptions above. Full reference results, query events and per-step timings remain in that JSON.','SmallBI')]
    for key in ('Q1','Q9','Q10'):
        story += question_block(public[key])
    story += [para('Relevant conventions: Q1 uses net-approved status and approved_on in the preceding completed month. Q9 uses net-rejected status and rejected_on in the preceding completed quarter. Q10 offers authorised aggregate alternatives and executes no SQL.','SmallBI'),PageBreak()]

    for title,keys,note in [
        ('Public questions | monthly approvals',('Q2',),'Q2 includes every completed month; zero activity is distinct from unavailable amount/FX.'),
        ('Public questions | country and inventory',('Q3','Q5'),'Q3 averages nonvoided claimable SGD amounts; country is provider geography and Unknown preserves missing mappings. Q5 includes inactive providers.'),
        ('Public questions | provider ranking',('Q4',),'Q4 compares nonvoided claimable SGD amounts and stable provider-ID ties; similar names are not automatically merged. Missing monetary values invalidate a complete global rank.'),
        ('Public questions | diagnoses and specialties',('Q6','Q7'),'Q6 counts distinct canonical nonvoided claims per diagnosis; diagnosis groups overlap and must not be summed as disjoint claims. Q7 uses doctor specialty lookup, preserving Unknown; a winning Unknown group would mean unattributed activity, not a named medical specialty.'),
        ('Public questions | monthly country comparison',('Q8',),'Q8 compares provider geography SG/MY over six completed months. Monetary amounts are assumed comparable SGD and visit volume is a distinct-claim proxy. Zero months are generated explicitly; missing FX/amounts remain unavailable. Country-filtered results cannot attribute orphan providers.'),
    ]:
        story.append(para(title,'TitleBI'))
        for key in keys:
            story += question_block(public[key])
        story.append(para(note,'SmallBI'))
        if keys!=('Q8',):
            story.append(PageBreak())
    story += [Spacer(1,6),para('Reproduce using README.md: install requirements.lock, run pytest, evaluate into evaluation/qwen_results.json, then run tools/build_report.py. Root submission.json exposes both commands; .env.example lists configuration. Supplied data, private .env and model weights are excluded from the source ZIP.','SmallBI')]

    destination=ROOT/'docs/report.pdf'
    def furniture(canvas,document):
        canvas.setStrokeColor(TEAL)
        canvas.setLineWidth(1)
        canvas.line(48,A4[1]-33,A4[0]-48,A4[1]-33)
        canvas.setFont('Helvetica',7)
        canvas.setFillColor(GRAY)
        canvas.drawString(48,24,'CLAIMS BI AGENT | MEASURED EVIDENCE | AS OF '+main['as_of'])
        canvas.drawRightString(A4[0]-48,24,str(document.page))
    document=SimpleDocTemplate(str(destination),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=47,bottomMargin=42,
        title='Claims BI Agent - Technical Submission',author='Candidate submission prepared with AI assistance')
    document.build(story,onFirstPage=furniture,onLaterPages=furniture)
    return destination


def render(path):
    import fitz
    from PIL import Image,ImageDraw
    destination=ROOT/'tmp/pdfs'
    destination.mkdir(parents=True,exist_ok=True)
    document=fitz.open(path)
    thumbnails=[]
    for index,page in enumerate(document):
        pixmap=page.get_pixmap(matrix=fitz.Matrix(1.4,1.4),alpha=False)
        image_path=destination/f'report-{index+1:02}.png'
        pixmap.save(image_path)
        preview=Image.open(image_path)
        preview.thumbnail((300,425))
        thumbnails.append(preview.copy())
    columns=3
    sheet=Image.new('RGB',(columns*320,((len(thumbnails)+columns-1)//columns)*455),'#dce3e9')
    draw=ImageDraw.Draw(sheet)
    for index,preview in enumerate(thumbnails):
        x=(index%columns)*320+10
        y=(index//columns)*455+20
        sheet.paste(preview,(x,y))
        draw.text((x,y-15),f'Page {index+1}',fill='black')
    sheet.save(destination/'contact-sheet.png')
    print(json.dumps({'pdf':'docs/report.pdf','pages':len(document),'rendered_preview':'tmp/pdfs/contact-sheet.png'}))
    document.close()


if __name__=='__main__':
    render(build())
