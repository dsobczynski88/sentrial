-- =====================================================================================================
-- Toy tables for the theory examples (SYNTHETIC). Small enough to check every result by hand.
--     psql -d rbqm -f docs/sql_guide/sql/03_toy_tables.sql
-- =====================================================================================================
\set ON_ERROR_STOP on

DROP SCHEMA IF EXISTS toy CASCADE;
CREATE SCHEMA toy;

CREATE TABLE toy.department (
    id              INTEGER     NOT NULL,
    department_name VARCHAR(40) NOT NULL,
    CONSTRAINT pk_department PRIMARY KEY (id),
    CONSTRAINT uc_department_name UNIQUE (department_name)
);

CREATE TABLE toy.employee (
    id            INTEGER       NOT NULL,
    employee_name VARCHAR(40)   NOT NULL,
    department_id INTEGER,
    manager_id    INTEGER,
    hire_date     DATE          NOT NULL,
    salary        NUMERIC(9, 2) NOT NULL,
    CONSTRAINT pk_employee PRIMARY KEY (id),
    CONSTRAINT fk_employee_department FOREIGN KEY (department_id) REFERENCES toy.department (id),
    CONSTRAINT fk_employee_manager FOREIGN KEY (manager_id) REFERENCES toy.employee (id)
);

CREATE TABLE toy.site_month (
    site_code        VARCHAR(5) NOT NULL,
    month_start_date DATE       NOT NULL,
    randomized_count INTEGER    NOT NULL,
    CONSTRAINT pk_site_month PRIMARY KEY (site_code, month_start_date)
);

INSERT INTO toy.department (id, department_name)
VALUES
    (1, 'Clinical Operations'),
    (2, 'Data Management'),
    (3, 'Biostatistics'),
    (4, 'Medical Writing');

-- Gray has no department (contractor); Medical Writing has no employees.
INSERT INTO toy.employee (id, employee_name, department_id, manager_id, hire_date, salary)
VALUES
    (1, 'Avery',  1, NULL, DATE '2019-03-01', 150000),
    (2, 'Blake',  1, 1,    DATE '2020-06-15', 110000),
    (3, 'Casey',  2, 1,    DATE '2021-01-10',  98000),
    (4, 'Devon',  2, 3,    DATE '2022-09-01',  85000),
    (5, 'Emery',  3, 1,    DATE '2020-02-20', 120000),
    (6, 'Finley', 3, 5,    DATE '2023-05-05',  98000),
    (7, 'Gray',   NULL, 2, DATE '2024-01-08',  72000);

INSERT INTO toy.site_month (site_code, month_start_date, randomized_count)
VALUES
    ('A', DATE '2026-01-01', 2),
    ('A', DATE '2026-02-01', 3),
    ('A', DATE '2026-03-01', 0),
    ('A', DATE '2026-04-01', 4),
    ('B', DATE '2026-01-01', 1),
    ('B', DATE '2026-02-01', 1),
    ('B', DATE '2026-03-01', 5),
    ('B', DATE '2026-04-01', 2);
