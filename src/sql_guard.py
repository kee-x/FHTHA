"""Fail-closed DuckDB query subset, explicit functions, and schema-aware resolution."""
import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import Scope, traverse_scope

from .config import Limits
from .errors import SafeError
from .schema import SAFE_SCHEMA

# Structural nodes and function names are separate positive allowlists. New parser
# features are rejected until reviewed, rather than implicitly gaining privileges.
STRUCTURES = set('''Select Union Intersect Except Subquery CTE With From Join Table
    TableAlias Identifier Column Alias Star Distinct Where Group Having Order Ordered
    Limit Offset Filter Window WindowSpec Partition Tuple Values Literal Null Boolean
    Paren And Or Not EQ NEQ GT GTE LT LTE Is In Between Exists Like ILike Add Sub Mul
    Div Mod Neg DataType DataTypeParam Interval Var When Qualify'''.split())
FUNCTIONS = set('''EXISTS COUNT SUM AVG MIN MAX ROUND COALESCE NULLIF ABS CEIL CEILING FLOOR
    SQRT POWER STDDEV STDDEV_POP STDDEV_SAMP VARIANCE VAR_POP VAR_SAMP COUNT_IF
    ROW_NUMBER RANK DENSE_RANK LAG LEAD FIRST_VALUE LAST_VALUE NTILE
    CASE IF CAST TRY_CAST DATE_TRUNC TIMESTAMP_TRUNC DATE_ADD DATE_SUB DATE_DIFF
    TIMESTAMP_ADD TIMESTAMP_SUB TIMESTAMP_DIFF EXTRACT YEAR MONTH DAY
    STRFTIME TIME_TO_STR LOWER UPPER LENGTH ISFINITE GREATEST LEAST'''.split())
TYPES = set('''BIGINT INT INTEGER SMALLINT TINYINT UBIGINT UINT USMALLINT UTINYINT
    DOUBLE FLOAT DECIMAL BOOLEAN VARCHAR TEXT DATE TIMESTAMP TIMESTAMPNTZ NULL UNKNOWN'''.split())
CLOCK_STRINGS = {'now', 'today', 'tomorrow', 'yesterday', 'current_date', 'current_timestamp', 'epoch', 'infinity', '-infinity'}


def _reject(message: str = 'This SQL structure or function is not authorised.', code: str = 'policy') -> None:
    raise SafeError(message, code)


def _check_nodes(tree: exp.Expression, limits: Limits) -> None:
    nodes = list(tree.walk())
    if len(nodes) > limits.max_ast_nodes:
        _reject('SQL exceeds the allowed complexity limit.', 'limit')
    for node in nodes:
        if isinstance(node, exp.Func) and type(node).__name__ not in STRUCTURES:
            function = node.name.upper() if isinstance(node, exp.Anonymous) else node.sql_name()
            if function not in FUNCTIONS or isinstance(node, exp.Anonymous):
                _reject()
        elif not isinstance(node, exp.Func) and type(node).__name__ not in STRUCTURES:
            _reject()
        if isinstance(node, exp.Identifier) and node.name.lower() == 'diagnosis_note':
            _reject('Clinical notes are restricted. Ask for aggregated diagnosis counts instead.', 'privacy')
        if isinstance(node, exp.Table):
            if not isinstance(node.this, exp.Identifier) or node.db or node.catalog:
                _reject('Only unqualified authorised analytical tables are permitted.')
            if set(node.args) - {'this', 'alias', 'db', 'catalog'}:
                _reject()
        if isinstance(node, exp.Column) and (node.db or node.catalog):
            _reject('Catalog and schema qualification are not authorised.')
        if isinstance(node, exp.With) and node.args.get('recursive'):
            _reject('Recursive queries are not authorised.')
        if isinstance(node, exp.CTE) and node.alias_or_name.lower() in SAFE_SCHEMA:
            _reject('CTE names may not shadow authorised tables.')
        if isinstance(node, exp.DataType):
            kind = str(node.this).split('.')[-1]
            if kind not in TYPES or node.args.get('nested'):
                _reject('Only reviewed scalar SQL types are authorised.')
        if isinstance(node, exp.Literal) and node.is_string and node.this.strip().lower() in CLOCK_STRINGS:
            _reject('Use explicit dates from the supplied reference date, not clock-relative literals.')
        if isinstance(node, exp.Sum) and isinstance(node.this, exp.Distinct):
            _reject('SUM(DISTINCT amount) is not a valid remedy for duplicated joins.')


def _resolve_columns(tree: exp.Expression) -> None:
    """Qualification alone leaves some whole-row/unresolved references intact."""
    temporal_columns = set()
    for scope in traverse_scope(tree):
        for source in scope.sources.values():
            if isinstance(source, exp.Table) and source.name.lower() not in SAFE_SCHEMA:
                _reject('The requested table is not in the authorised schema.')
        for column in scope.columns:
            if not column.table:
                # SQL permits projection aliases in ORDER BY. All other actual
                # columns must resolve; in particular SELECT relation AS object.
                order = column.find_ancestor(exp.Order)
                if order and column.name in scope.expression.named_selects:
                    continue
                raise SafeError('A column is unknown or ambiguous in the authorised schema.', 'resolution', True)
            current = scope
            source = None
            while current is not None:
                source = current.sources.get(column.table)
                if source is not None:
                    break
                current = current.parent
            if isinstance(source, exp.Table):
                if column.name.lower() not in SAFE_SCHEMA.get(source.name.lower(), {}):
                    raise SafeError('A column is unknown or restricted in the authorised schema.', 'resolution', True)
                if SAFE_SCHEMA[source.name.lower()][column.name.lower()] in ('DATE','TIMESTAMP'):
                    temporal_columns.add(id(column))
            elif isinstance(source, Scope):
                names = source.outer_columns or source.expression.named_selects
                if column.name not in names:
                    raise SafeError('A derived column cannot be resolved.', 'resolution', True)
            else:
                raise SafeError('A relation alias cannot be resolved.', 'resolution', True)
    for cast in tree.find_all(exp.Cast, exp.TryCast):
        if str(cast.to.this).split('.')[-1] not in ('DATE','TIMESTAMP','TIMESTAMPNTZ'):
            continue
        value = cast.this
        if isinstance(value, exp.Literal) and value.is_string:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}([ T][0-9:.+Z-]+)?',value.this):
                _reject('Temporal literals must be explicit ISO dates or timestamps.')
        elif isinstance(value, exp.Column):
            if id(value) not in temporal_columns:
                _reject('Temporal casts require a known source date or timestamp column.')
        elif not isinstance(value,(exp.Null,exp.Cast,exp.TryCast,exp.TimestampTrunc,exp.DateTrunc,exp.DateAdd,exp.DateSub)):
            _reject('Computed text may not be cast to a clock-relative date.')


def validate_sql(sql: str, limits: Limits = Limits()) -> str:
    if not isinstance(sql, str) or not sql.strip() or len(sql) > limits.max_sql_chars:
        raise SafeError('Supply a nonempty SQL query within the size limit.', 'limit')
    try:
        statements = sqlglot.parse(sql, read='duckdb')
        if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.Union, exp.Intersect, exp.Except)):
            _reject('Exactly one read-only analytical SELECT statement is required.')
        tree = statements[0]
        _check_nodes(tree, limits)
        def private_name_source(source) -> bool:
            if isinstance(source,exp.Table):
                return source.name.lower()=='doctor'
            if isinstance(source,Scope) and 'name' not in source.expression.named_selects and 'name' not in source.outer_columns:
                return any(private_name_source(item) for item in source.sources.values())
            return False
        for scope in traverse_scope(tree):
            for column in scope.columns:
                if column.name.lower() == 'name':
                    sources = [scope.sources.get(column.table)] if column.table else scope.sources.values()
                    if any(private_name_source(source) for source in sources):
                        _reject('Doctor names are identifying information and are restricted.', 'privacy')
        tree = qualify(tree, dialect='duckdb', schema=SAFE_SCHEMA, expand_stars=True,
                       validate_qualify_columns=True, allow_partial_qualification=False)
        _check_nodes(tree, limits)
        _resolve_columns(tree)
        # Comments are discarded, identifiers quoted, syntax emitted in the
        # engine dialect. Execute this canonical form, never the original input.
        for node in tree.walk():
            node.comments = None
        canonical = tree.sql(dialect='duckdb', unsupported_level=sqlglot.ErrorLevel.RAISE)
        # Reparse emitted SQL to catch serializer/parser disagreement.
        reparsed = sqlglot.parse(canonical, read='duckdb')
        if len(reparsed) != 1:
            _reject()
        _check_nodes(reparsed[0], limits)
        _resolve_columns(reparsed[0])
        return canonical
    except SafeError:
        raise
    except (SqlglotError, ValueError, TypeError, RecursionError, KeyError):
        # Never echo parser snippets: they can contain attacker-supplied literals.
        raise SafeError('SQL syntax or column resolution is invalid for the authorised schema.', 'resolution', True) from None
