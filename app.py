from flask import Flask, render_template, request, jsonify, session
import ast
import math
import operator
import uuid

app = Flask(__name__)
app.secret_key = "change-this-in-production"

# In-memory history keyed by session
HISTORIES = {}

ALLOWED_FUNCS = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "log": math.log10,
    "ln": math.log,
    "log2": math.log2,
    "sqrt": math.sqrt,
    "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x),
    "exp": math.exp,
    "abs": abs,
    "floor": math.floor,
    "ceil": math.ceil,
    "round": round,
    "pow": math.pow,
    "pi": math.pi,
    "e": math.e,
}

ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Mod: operator.mod,
}


def factorial_safe(n):
    if not float(n).is_integer() or n < 0 or n > 170:
        raise ValueError("factorial domain")
    return math.factorial(int(n))


ALLOWED_FUNCS["fact"] = factorial_safe


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Num):  # py3.7
        return node.n
    if isinstance(node, ast.BinOp) and type(node.op) in ALLOWED_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Div) and right == 0:
            raise ZeroDivisionError("division by zero")
        return ALLOWED_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in ALLOWED_OPS:
        return ALLOWED_OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if name not in ALLOWED_FUNCS:
            raise ValueError("function not allowed")
        args = [_eval_node(a) for a in node.args]
        return ALLOWED_FUNCS[name](*args)
    if isinstance(node, ast.Name) and node.id in ("pi", "e"):
        return ALLOWED_FUNCS[node.id]
    raise ValueError("invalid expression")


def safe_eval(expr: str, angle_mode: str = "deg"):
    expr = expr.strip().replace("^", "**")
    tree = ast.parse(expr, mode="eval")

    def wrap_trig(fn, x):
        if angle_mode == "deg" and fn in (math.sin, math.cos, math.tan):
            x = math.radians(x)
        return fn(x)

    # angle wrapping for named trig calls is handled in JS; backend uses radians
    value = _eval_node(tree)
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        raise ValueError("undefined")
    return value


def sid():
    if "sid" not in session:
        session["sid"] = uuid.uuid4().hex
    return session["sid"]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/calculate", methods=["POST"])
def calculate():
    data = request.get_json(silent=True) or {}
    expr = data.get("expression", "")
    angle = data.get("angle", "deg")
    try:
        result = safe_eval(expr, angle)
        # normalize -0
        if result == 0:
            result = 0
        key = sid()
        HISTORIES.setdefault(key, [])
        HISTORIES[key].insert(0, {"expression": expr, "result": result})
        HISTORIES[key] = HISTORIES[key][:50]
        return jsonify({"ok": True, "result": result})
    except ZeroDivisionError:
        return jsonify({"ok": False, "error": "Error"}), 400
    except Exception:
        return jsonify({"ok": False, "error": "Error"}), 400


@app.route("/api/history", methods=["GET"])
def history():
    return jsonify(HISTORIES.get(sid(), []))


@app.route("/api/history", methods=["DELETE"])
def clear_history():
    HISTORIES[sid()] = []
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)