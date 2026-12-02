# Running the restored shop

The shopping module contains 56 products and 19 controlled incident options. Run from the project root after activating `.venv` and installing `requirements-shop.txt`.

Immediate local demo (SQLite):

```sh
python -m shopping --database sqlite --port 8910
```

Open http://127.0.0.1:8910 and http://127.0.0.1:8910/ops. The SQLite demo is a separate database and does not display existing MySQL orders.

For your existing MySQL database, recreate the missing private connection configuration once:

```sh
python -m shopping.setup_mysql
python -m shopping --database mysql --port 8910
```

Enter your MySQL root password at the hidden local prompt. Setup uses the existing incident_shop database and resets the scoped app user's credential; it does not drop tables or clear orders. Root credentials are not saved. The ZIP excludes shopping/.local/mysql.json.

Payments remain simulated. Keep the terminal running; Ctrl+C stops the services. ML training alone does not start either website. Your separately trained learning_run model is preserved; the lab's default model path remains ml/final_model/model.joblib.
