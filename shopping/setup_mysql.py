"""Create an isolated database and scoped account; root password stays in memory."""
import getpass,json,os,secrets,sys
from pathlib import Path
import pymysql

def main():
    password=sys.stdin.readline().rstrip('\n') if '--stdin' in sys.argv else getpass.getpass('MySQL root password: ')
    try:
        connection=pymysql.connect(unix_socket='/tmp/mysql.sock',user='root',password=password,autocommit=True)
        password=None
        app_password=secrets.token_urlsafe(32)
        with connection.cursor() as cursor:
            cursor.execute('CREATE DATABASE IF NOT EXISTS incident_shop CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            cursor.execute("CREATE USER IF NOT EXISTS 'incident_shop_app'@'localhost' IDENTIFIED BY %s",(app_password,))
            cursor.execute("ALTER USER 'incident_shop_app'@'localhost' IDENTIFIED BY %s",(app_password,))
            cursor.execute("GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, REFERENCES ON incident_shop.* TO 'incident_shop_app'@'localhost'")
        connection.close()
        directory=Path(__file__).parent/'.local';directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        path=directory/'mysql.json'
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,'w') as f:json.dump({'unix_socket':'/tmp/mysql.sock','user':'incident_shop_app','password':app_password,'database':'incident_shop'},f)
        print('MySQL database and restricted application account configured. Root credential was not saved.',flush=True)
    except Exception as exc:
        print('MySQL setup failed: '+type(exc).__name__,file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
