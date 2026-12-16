import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # **Notebook preparation**
    """)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## **Imports**
    """)


@app.cell
def _():
    import os
    import sqlalchemy

    from pathlib import Path
    from dotenv import dotenv_values

    import numpy as np
    import pandas as pd

    import matplotlib.pyplot as plt
    import seaborn as sns

    return Path, dotenv_values, sqlalchemy


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## **Custom methods**
    """)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## **Variables**
    """)


@app.cell
def _(Path):
    base_dir = Path(__file__).resolve().parents[2]
    env = base_dir / "env" / ".env"
    return (env,)


@app.cell
def _(dotenv_values, env, sqlalchemy):
    conf = dotenv_values(env)
    POSTGRES_USER = conf["POSTGRES_USER"]
    POSTGRES_PASSWORD = conf["POSTGRES_PASSWORD"]
    POSTGRES_HOST = conf["POSTGRES_HOST"]
    POSTGRES_PORT = conf["POSTGRES_PORT"]
    POSTGRES_DB = conf["POSTGRES_DB"]

    DATABASE_URL = f"postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    engine = sqlalchemy.create_engine(DATABASE_URL)
    return (engine,)


@app.cell
def _(engine, mo):
    _tables = mo.sql(
        f"""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public' 
          AND table_type = 'BASE TABLE';
        """,
        engine=engine
    )


@app.cell
def _(engine, mo):
    df = mo.sql(
        f"""
        SELECT * FROM chunks
        """,
        engine=engine
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Для выдачи только полезных чанков с базовой фильтрацией можно воспользоваться данным SQL-запросом:


    SELECT * FROM chunks
    WHERE NOT (
        COALESCE(metadata -> 'doc_structure_path', '[]'::jsonb)
        ?| ARRAY[
            'См. также',
            'Примечания',
            'Литература',
            'Ссылки'
        ]
    )
    """)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # **Analysis**
    """)


if __name__ == "__main__":
    app.run()
