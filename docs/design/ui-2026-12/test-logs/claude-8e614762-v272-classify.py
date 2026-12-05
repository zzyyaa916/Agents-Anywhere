# 临时核验：v2_72 无版本库识别分支（真实 PostgreSQL，每例独立新库）
import asyncio,subprocess,sys
from sqlalchemy import create_engine,text,inspect
from agent_server.infra.db.migrations import upgrade_database,classify_database,UnversionedDatabase,DatabaseMigrationError,CURRENT_SCHEMA_REVISION
PGB="/var/lib/ai-agents/claude/micromamba/envs/aa-testpg/bin"
CASES=[("complete-v72",(),UnversionedDatabase("v2","v2_72")),
 ("v72-without-v70-cache",("skillsmp_cache",),UnversionedDatabase("unknown")),
 ("v72-without-device-tables",("device_system_cache","server_backups","session_ui_defaults"),UnversionedDatabase("unknown")),
 ("v72-partial-device",("server_backups",),UnversionedDatabase("unknown"))]
print("CURRENT_SCHEMA_REVISION",CURRENT_SCHEMA_REVISION); bad=0
for i,(name,drop,exp) in enumerate(CASES):
    db=f"aa_k1_v272_case{i}_test"; subprocess.run([f"{PGB}/createdb","-h","127.0.0.1","-p","56450","-U","k1_test",db],check=True)
    url=f"postgresql+asyncpg://k1_test@127.0.0.1:56450/{db}"
    upgrade_database(db_url=url,revision="v2_72")
    eng=create_engine(url.replace("+asyncpg","+psycopg"))
    with eng.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))
        for t in drop: c.execute(text(f"DROP TABLE {t}"))
    got=asyncio.run(classify_database(url))
    extra=""
    if exp.kind=="unknown":
        try: upgrade_database(db_url=url); extra="UPGRADE-DID-NOT-RAISE"
        except DatabaseMigrationError as e: extra="upgrade refused"
        extra+=f"; alembic_version present={'alembic_version' in inspect(eng).get_table_names()}"
    else:
        upgrade_database(db_url=url)
        with eng.connect() as c: extra="after upgrade version="+c.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    ok=(got==exp) and "DID-NOT" not in extra and "present=True" not in extra
    bad+=not ok; print(("PASS" if ok else "FAIL"),name,"got=",got,"expected=",exp,"|",extra); eng.dispose()
print("RESULT", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)
