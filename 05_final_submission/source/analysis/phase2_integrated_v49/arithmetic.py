"""Check complete, unscaled numeric equalities, never arbitrary expression tails."""
import ast
import re
from fractions import Fraction

CHARS=r'0-9,.\s()+−×÷*/\-'
LEFT=re.compile('['+CHARS+']*$')
RIGHT=re.compile('['+CHARS+']*')
NUMBER=re.compile(r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?')

def value(expression):
    s=expression.replace('−','-').replace('×','*').replace('÷','/')
    if len(s)>512:raise ValueError('expression_too_long')
    # Tokenize first; comma grouping and unsupported notation cannot silently change values.
    i=0;tokens=[]
    while i<len(s):
        if s[i].isspace():i+=1;continue
        if s[i]in '+-*/()':tokens.append(s[i]);i+=1;continue
        m=NUMBER.match(s,i)
        if not m:raise ValueError('unsupported_numeric_token')
        tokens.append(m[0].replace(',',''));i=m.end()
    normalized=' '.join(tokens)
    tree=ast.parse(normalized,mode='eval').body
    if len(list(ast.walk(tree)))>128:raise ValueError('expression_too_complex')
    def ev(n):
        if isinstance(n,ast.Constant)and type(n.value)in (int,float):
            # Preserve the original decimal token, avoiding floating-point rounding.
            return Fraction(ast.get_source_segment(normalized,n))
        if isinstance(n,ast.UnaryOp)and isinstance(n.op,(ast.USub,ast.UAdd)):
            return -ev(n.operand)if isinstance(n.op,ast.USub)else ev(n.operand)
        if isinstance(n,ast.BinOp):
            a,b=ev(n.left),ev(n.right)
            if isinstance(n.op,ast.Add):return a+b
            if isinstance(n.op,ast.Sub):return a-b
            if isinstance(n.op,ast.Mult):return a*b
            if isinstance(n.op,ast.Div):return a/b
        raise ValueError('unsupported_operator')
    return ev(tree),any(isinstance(n,ast.BinOp)for n in ast.walk(tree))

def scan(text):
    rows=[];skipped=[]
    for eq in re.finditer('=',text):
        lm=LEFT.search(text[:eq.start()]);rm=RIGHT.match(text,eq.end())
        lstart=lm.start();rend=rm.end();left=lm[0].strip();right=rm[0].strip()
        if not left or not right:continue
        # Sentence punctuation can surround a formula but is not a decimal token.
        left=left.lstrip('.,').strip();right=right.rstrip('.,').strip()
        before=text[:lstart].rstrip();after=text[rend:].lstrip()
        reason=None
        if before and (before[-1]in '_%]' or before.endswith(('원','만원','억원')) or (before[-1].isalnum() and not lm[0][:1].isspace()) or (before[-1].isascii() and before[-1].isalnum() and left[:1]in '+-−*/')):reason='possible_partial_expression_or_unit'
        if after and (re.match(r'(만|억|천|백|십|%|[A-Za-z_])',after)):reason='scaled_or_unsupported_unit'
        # Remove balanced enclosing prose parentheses spanning the entire equality.
        while left.startswith('(')and right.endswith(')')and left.count('(')>left.count(')')and right.count(')')>right.count('('):
            left=left[1:].strip();right=right[:-1].strip()
        expression=left+'='+right
        if not reason:
            try:
                a,la=value(left);b,ra=value(right)
                if not(la or ra):continue
            except (ValueError,SyntaxError,ZeroDivisionError,RecursionError)as exc:
                reason=type(exc).__name__
        if reason:
            skipped.append(dict(expression=expression,reason=reason,span=[lstart,rend]));continue
        rows.append(dict(expression=expression,matches=a==b,expected_exact=str(a),reported_exact=str(b),span=[lstart,rend]))
    return dict(checked_equations=len(rows),mismatches=sum(not r['matches']for r in rows),equations=rows,
                skipped_candidates=skipped,coverage='Complete unscaled numeric equalities with parentheses and + - * / only. Unsupported or ambiguous candidates are skipped, not certified. No unit, omitted-income, or prose correctness guarantee.',prose_fully_verified=False)
