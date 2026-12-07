from datetime import date

import pytest

from evaluation.evaluate import answer_complete, equivalent_rows
from evaluation.fixtures import make_database
from evaluation.references import reference_queries
from src.agent import run_agent
from src.database import execute_sql
from tests.test_agent import ScriptedPlanner,plan


@pytest.mark.parametrize('amount',[120,777])
@pytest.mark.parametrize('as_of,expected_count',[(date(2024,1,31),1),(date(2024,2,29),2),(date(2024,3,31),7)])
def test_changed_data_and_dates(tmp_path,monkeypatch,amount,as_of,expected_count):
    path=tmp_path/'modified.duckdb'
    make_database(path,amount)
    monkeypatch.setenv('CLAIMS_DB',str(path))
    # Scripted SQL proves execution/data independence, NOT language comprehension.
    query='SELECT count(*) AS canonical_claims FROM claim'
    response=run_agent('Count the canonical claims known by the reference date',as_of,ScriptedPlanner(plan(query)))
    assert response['data']['rows']==[[expected_count]]
    response=run_agent('What claimable value is recorded for claim one?',as_of,ScriptedPlanner(plan('SELECT claim_amt FROM claim WHERE claim_id=1')))
    assert float(response['data']['rows'][0][0]) == (amount if as_of>=date(2024,3,5) else 100)
    assert answer_complete(response)


def test_reference_values_are_independent_of_agent_plan(database):
    queries=reference_queries(date(2024,3,31))
    assert execute_sql(queries['Q1'],date(2024,3,31)).rows==[(2,)]
    assert execute_sql(queries['Q9'],date(2024,3,31)).rows==[(0,)]
    q2=execute_sql(queries['Q2'],date(2024,3,31)).rows
    assert len(q2)==12
    assert q2[-1]==(date(2024,2,1),220,0)
    assert q2[-2]==(date(2024,1,1),0,0)
    q3=execute_sql(queries['Q3'],date(2024,3,31)).rows
    assert q3==[('MY',150,0),('SG',None,1),('Unknown',None,1)]
    q4=execute_sql(queries['Q4'],date(2024,3,31)).rows
    assert len(q4)==3 and all(row[-1] is False for row in q4)
    q5=execute_sql(queries['Q5'],date(2024,3,31)).rows
    assert q5==[(1,'GP',2),(2,'Specialist',1)]
    assert execute_sql(queries['Q6'],date(2024,3,31)).rows==[('A','Reference A',2),('B','Reference B',1)]
    assert execute_sql(queries['Q7'],date(2024,3,31)).rows==[('General Practice',3)]
    q8=execute_sql(queries['Q8'],date(2024,3,31)).rows
    assert len(q8)==12
    assert q8[-2:]==[(date(2024,2,1),'MY',300,2,0),(date(2024,2,1),'SG',80,1,0)]


def test_reference_comparator():
    assert equivalent_rows([['MY','10.25',3],['SG',20,4]],[['SG',20,4],['MY',10.25,3]])
    assert equivalent_rows([[3,10.25,'Malaysia']],[['MY',10.25,3]])
    assert not equivalent_rows([['MY',11.25,3]],[['MY',10.25,3]])
    assert not equivalent_rows([[None]],[[0]])
    assert not equivalent_rows([[1]],[[True]])
