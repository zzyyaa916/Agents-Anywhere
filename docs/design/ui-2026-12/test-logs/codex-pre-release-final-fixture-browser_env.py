import os,pathlib
base=pathlib.Path(__file__).resolve().parent.parent
os.environ.update(AGENT_SERVER_DB_URL='postgresql+asyncpg://final_test@127.0.0.1:56445/aa_final_browser_test',
    AGENT_SERVER_ACCOUNT_USAGE_POLLING='0',AGENT_SERVER_CORS_ORIGINS='http://127.0.0.1:18773',
    AGENT_SERVER_FILES_DIR='/var/tmp/aa-pre-release-final-browser-files',TZ='Asia/Shanghai')
