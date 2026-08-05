"""Formula dependency parsing, DAG construction, and safe evaluation."""

import ast
import re
from collections import defaultdict
from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .schemas import FormulaNode, GraphData, MergedHistory, Observation, RowRole


CELL_REFERENCE = re.compile(r"(?:(?:'[^']+'|[A-Za-z0-9_ &()\-]+)!)?\$?[A-Z]{1,3}\$?(\d+)")
SUM_RANGE = re.compile(r"SUM\(\$?[A-Z]{1,3}\$?(\d+):\$?[A-Z]{1,3}\$?(\d+)\)", re.I)


class DependencyGraph:
    def build(self, history: MergedHistory) -> GraphData:
        by_line: Dict[str, List[Observation]] = defaultdict(list)
        for observation in history.observations:
            by_line[observation.line_item_id].append(observation)
        row_to_line = {int(metadata["sourceRow"]): line_item_id for line_item_id, metadata in history.line_items.items()}
        nodes: Dict[str, FormulaNode] = {}
        for line_item_id, metadata in history.line_items.items():
            items = by_line.get(line_item_id, [])
            formula = next((item.formula for item in items if item.formula), None)
            if formula is None and metadata.get("role") == RowRole.CALCULATED_AMOUNT.value and metadata.get("section") == "Memorandum":
                formula = metadata.get("annualFormula")
            role = RowRole(str(metadata["role"]))
            dependencies = tuple(sorted({row_to_line[row] for row in self.referenced_rows(formula) if row in row_to_line}))
            nodes[line_item_id] = FormulaNode(line_item_id, metadata.get("label"), role, formula, dependencies, int(metadata["sourceRow"]))
        return GraphData(nodes, self._topological_order(nodes))

    def referenced_rows(self, formula: Optional[str]) -> Set[int]:
        return {int(match.group(1)) for match in CELL_REFERENCE.finditer(formula or "")}

    def _topological_order(self, nodes: Mapping[str, FormulaNode]) -> List[str]:
        temporary, permanent, order = set(), set(), []

        def visit(node_id: str) -> None:
            if node_id in permanent:
                return
            if node_id in temporary:
                raise ValueError("Formula dependency cycle detected at '{}'".format(node_id))
            temporary.add(node_id)
            for dependency in nodes[node_id].dependencies:
                if dependency in nodes:
                    visit(dependency)
            temporary.remove(node_id); permanent.add(node_id); order.append(node_id)

        for node_id in sorted(nodes):
            visit(node_id)
        return order


class FormulaEvaluator:
    def __init__(self, graph: GraphData) -> None:
        self.graph = graph
        self.row_to_line = {node.source_row: line_item_id for line_item_id, node in graph.nodes.items()}

    def evaluate(self, formula: str, values: Mapping[str, float]) -> Optional[float]:
        expression = formula.lstrip("=").strip()
        if expression.upper().startswith("IFERROR(") and expression.endswith(")"):
            expression = self._first_argument(expression[8:-1])
            try:
                return self._expression(expression, values)
            except (ArithmeticError, ValueError, ZeroDivisionError):
                return None
        return self._expression(expression, values)

    def _first_argument(self, text: str) -> str:
        depth, in_quotes = 0, False
        for index, character in enumerate(text):
            if character == '"': in_quotes = not in_quotes
            elif not in_quotes and character == "(": depth += 1
            elif not in_quotes and character == ")": depth -= 1
            elif not in_quotes and character == "," and depth == 0: return text[:index]
        return text

    def _expression(self, expression: str, values: Mapping[str, float]) -> float:
        expression = SUM_RANGE.sub(lambda match: self._sum_expression(int(match.group(1)), int(match.group(2))), expression)

        def replace(match: re.Match) -> str:
            row = int(match.group(1)); line = self.row_to_line.get(row)
            if line is None: raise ValueError("Unmapped formula row {}".format(row))
            return "value({!r})".format(line)

        tree = ast.parse(CELL_REFERENCE.sub(replace, expression), mode="eval")

        def evaluate(node: ast.AST) -> float:
            if isinstance(node, ast.Expression): return evaluate(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return float(node.value)
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                value = evaluate(node.operand); return value if isinstance(node.op, ast.UAdd) else -value
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                left, right = evaluate(node.left), evaluate(node.right)
                if isinstance(node.op, ast.Add): return left + right
                if isinstance(node.op, ast.Sub): return left - right
                if isinstance(node.op, ast.Mult): return left * right
                return left / right
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "value" and len(node.args) == 1 and isinstance(node.args[0], ast.Constant):
                    return float(values.get(str(node.args[0].value), 0.0))
                if node.func.id == "sum_values": return sum(evaluate(argument) for argument in node.args)
            raise ValueError("Unsupported formula syntax")
        return evaluate(tree)

    def _sum_expression(self, start_row: int, end_row: int) -> str:
        items = ["value({!r})".format(self.row_to_line[row]) for row in range(min(start_row, end_row), max(start_row, end_row) + 1) if row in self.row_to_line]
        return "sum_values({})".format(",".join(items))
