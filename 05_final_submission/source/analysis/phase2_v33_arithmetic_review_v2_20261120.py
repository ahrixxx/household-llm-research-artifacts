"""Read-only review v2: punctuation-safe numeric equations; runtime audit unchanged."""
import re,ast
from fractions import Fraction
PATTERN=re.compile(r'(?<![\d.,])([−-]?\d[\d,]*(?:\.\d+)?(?:\s*[+−×÷*/-]\s*[−-]?\d[\d,]*(?:\.\d+)?)+)\s*=\s*([−-]?\d[\d,]*(?:\.\d+)?)(?![\d,]|\.\d)')
def value(s):
    s=s.replace(',','').replace('−','-').replace('×','*').replace('÷','/')
    node=ast.parse(s,mode='eval').body
    def ev(n):
        if isinstance(n,ast.Constant)and type(n.value)in [int,float]:return Fraction(str(n.value))
        if isinstance(n,ast.UnaryOp)and isinstance(n.op,ast.USub):return -ev(n.operand)
        if isinstance(n,ast.BinOp):
            a,b=ev(n.left),ev(n.right)
            if isinstance(n.op,ast.Add):return a+b
            if isinstance(n.op,ast.Sub):return a-b
            if isinstance(n.op,ast.Mult):return a*b
            if isinstance(n.op,ast.Div):return a/b
        raise ValueError('unsupported arithmetic')
    return ev(node)
def scan(text):
    rows=[]
    for m in PATTERN.finditer(text):
        # Korean scaled amounts require semantic interpretation; avoid treating 만원 as 원.
        suffix=text[m.end():m.end()+5]
        if re.match(r'\s*(만|억|천|백|십|%)',suffix):continue
        try:a,b=value(m[1]),value(m[2])
        except (ValueError,ZeroDivisionError,SyntaxError):continue
        rows.append(dict(expression=m.group(),matches=a==b,expected_exact=str(a),reported_exact=str(b),span=list(m.span())))
    return dict(checked_equations=len(rows),mismatches=sum(not r['matches']for r in rows),equations=rows,coverage='Explicit unscaled numeric + - * / equations only; units, omitted deductions, assumptions and free prose require structured checks and semantic review',prose_fully_verified=False)
