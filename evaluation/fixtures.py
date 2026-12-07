from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def make_database(path: Path, amount: int = 120) -> None:
    """Independent tiny same-schema fixture; contains only synthetic identifiers."""
    if path.exists():
        raise ValueError('Refusing to overwrite an existing database.')
    path.parent.mkdir(parents=True,exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute((ROOT / 'schema.sql').read_text())
    con.execute("INSERT INTO provider VALUES (1,'Alpha',1,'SG','C'),(2,'Beta',2,'MY','N'),(3,'Idle',1,'SG','C')")
    con.execute("INSERT INTO doctor VALUES (1,'PRIVATE_DOCTOR_SENTINEL','10'),(2,'PRIVATE_DOCTOR_SENTINEL','20')")
    con.execute("INSERT INTO lookup VALUES ('PROVIDER_TYPE','001','GP'),('PROVIDER_TYPE','002','Specialist'),('SPECIALTY','10','General Practice'),('SPECIALTY','20','Cardiology'),('PROVIDER_REGION','C','Central'),('PROVIDER_REGION','C','Central')")
    con.execute("INSERT INTO ref_icd VALUES (10,'A','Reference A'),(20,'B','Reference B')")
    con.execute("INSERT INTO drug VALUES (1,'Reference drug','001')")
    rows = [
        (1,1,'1','2024-01-15','2024-01-17',None,None,'SGD',1,100,110,'1','2024-01-18'),
        (1,1,'1','2024-01-15','2024-02-10',None,None,'SGD',1,amount,132,'1','2024-03-05'),
        (2,2,'2','2024-02-15','2024-02-16',None,None,'MYR',3.3,330,363,'1','2024-02-17'),
        (3,1,'1','2024-02-20',None,'2024-03-03',None,'SGD',1,80,88,'2','2024-03-04'),
        (4,99,'','2024-03-10',None,None,None,'MYR',None,50,55,'1','2024-03-11'),
        (5,1,'1','2024-03-12','2024-03-13',None,'2024-03-14','SGD',1,90,99,'1','2024-03-15'),
        (6,1,'1','2024-04-01',None,None,None,'SGD',1,900,990,'1','2024-03-20'),
        (7,2,'2','2024-02-29','2024-03-01',None,None,'MYR',3.3,660,726,'1','2024-03-02'),
        (8,1,'1','2024-03-01',None,None,None,'SGD',1,None,20,'1','2024-03-02'),
    ]
    con.executemany('INSERT INTO claim VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', rows)
    con.execute("INSERT INTO claim_diagnosis VALUES (1,10,'RESTRICTED_NOTE_SENTINEL'),(1,10,'RESTRICTED_NOTE_SENTINEL'),(1,20,'RESTRICTED_NOTE_SENTINEL'),(2,10,'RESTRICTED_NOTE_SENTINEL')")
    con.execute('INSERT INTO claim_drug VALUES (1,1,1,5),(1,1,1,5)')
    con.close()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Create a NEW same-schema synthetic fixture; never overwrite supplied data.')
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--amount',type=int,default=777)
    args = parser.parse_args()
    make_database(args.output,args.amount)
    print('Created synthetic same-schema test database.')
