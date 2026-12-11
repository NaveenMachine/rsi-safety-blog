"""Preprocessing utilities for taxonomy merging.

Functions:
- normalize_text(text): lowercase, remove special chars, collapse spaces
- lemmatize_word(word): minimal rule-based English lemmatizer
- normalize_and_lemmatize(text): full pipeline
- split_path(path): split category_path into level names
- load_source(path, source_name): load CSV with source label
- remove_prefix_paths_fast(paths): keep only leaf paths
"""
import re
import unicodedata
import pandas as pd

_SPECIAL_MAP = str.maketrans({
    '&': ' and', '/': ' ', '-': ' ', "'": ' ', ',': ' ',
    '(': ' ', ')': ' ', '[': ' ', ']': ' ', '{': ' ', '}': ' ',
    '"': ' ', '\u2019': ' ', '\u2018': ' ', '\u201c': ' ', '\u201d': ' ',
    '\u2013': ' ', '\u2014': ' ', '\u00a0': ' ', '|': ' ',
})

def ascii_normalize(text):
    """Convert accented characters to ASCII equivalents."""
    nfkd = unicodedata.normalize('NFKD', text)
    return nfkd.encode('ascii', 'ignore').decode('ascii')

def normalize_text(text):
    """Lowercase, replace special chars with spaces, collapse whitespace."""
    text = ascii_normalize(text)
    text = text.strip().translate(_SPECIAL_MAP).lower()
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()

# Irregular plurals and words that should not be lemmatized
_IRREGULAR = {
    'women': 'woman', 'men': 'man', 'children': 'child',
    'feet': 'foot', 'teeth': 'tooth', 'mice': 'mouse',
    'geese': 'goose', 'oxen': 'ox', 'people': 'person',
    'status': 'status', 'bus': 'bus', 'class': 'class',
    'glass': 'glass', 'pass': 'pass', 'grass': 'grass',
    'address': 'address', 'dress': 'dress', 'business': 'business',
    'process': 'process', 'success': 'success', 'access': 'access',
    'excess': 'excess', 'news': 'news', 'this': 'this', 'that': 'that',
    'which': 'which', 'who': 'who', 'whom': 'whom', 'whose': 'whose',
    'what': 'what', 'where': 'where', 'when': 'when', 'how': 'how',
    'why': 'why', 'can': 'can', 'could': 'could', 'should': 'should',
    'would': 'would', 'will': 'will', 'shall': 'shall', 'may': 'may',
    'might': 'might', 'must': 'must', 'do': 'do', 'does': 'does',
    'did': 'did', 'done': 'done', 'doing': 'doing', 'make': 'make',
    'makes': 'make', 'made': 'make', 'making': 'make', 'take': 'take',
    'takes': 'take', 'took': 'take', 'taken': 'take', 'taking': 'take',
    'go': 'go', 'goes': 'go', 'went': 'go', 'gone': 'go', 'going': 'go',
    'come': 'come', 'comes': 'come', 'came': 'come', 'coming': 'come',
    'see': 'see', 'sees': 'see', 'saw': 'see', 'seen': 'see', 'seeing': 'see',
    'know': 'know', 'knows': 'know', 'knew': 'know', 'known': 'know', 'knowing': 'know',
    'think': 'think', 'thinks': 'think', 'thought': 'think', 'thinking': 'think',
    'want': 'want', 'wants': 'want', 'wanted': 'want', 'wanting': 'want',
    'need': 'need', 'needs': 'need', 'needed': 'need', 'needing': 'need',
    'use': 'use', 'uses': 'use', 'used': 'use', 'using': 'use',
    'like': 'like', 'likes': 'like', 'liked': 'like', 'liking': 'like',
    'love': 'love', 'loves': 'love', 'loved': 'love', 'loving': 'love',
    'give': 'give', 'gives': 'give', 'gave': 'give', 'given': 'give', 'giving': 'give',
    'get': 'get', 'gets': 'get', 'got': 'get', 'getting': 'get',
    'find': 'find', 'finds': 'find', 'found': 'find', 'finding': 'find',
    'tell': 'tell', 'tells': 'tell', 'told': 'tell', 'telling': 'tell',
    'ask': 'ask', 'asks': 'ask', 'asked': 'ask', 'asking': 'ask',
    'work': 'work', 'works': 'work', 'worked': 'work', 'working': 'work',
    'call': 'call', 'calls': 'call', 'called': 'call', 'calling': 'call',
    'try': 'try', 'tries': 'try', 'tried': 'try', 'trying': 'try',
    'keep': 'keep', 'keeps': 'keep', 'kept': 'keep', 'keeping': 'keep',
    'begin': 'begin', 'begins': 'begin', 'began': 'begin', 'begun': 'begin', 'beginning': 'begin',
    'seem': 'seem', 'seems': 'seem', 'seemed': 'seem', 'seeming': 'seem',
    'feel': 'feel', 'feels': 'feel', 'felt': 'feel', 'feeling': 'feel',
    'leave': 'leave', 'leaves': 'leave', 'left': 'leave', 'leaving': 'leave',
    'put': 'put', 'puts': 'put', 'putting': 'put',
    'mean': 'mean', 'means': 'mean', 'meant': 'mean', 'meaning': 'mean',
    'show': 'show', 'shows': 'show', 'showed': 'show', 'shown': 'show', 'showing': 'show',
    'hear': 'hear', 'hears': 'hear', 'heard': 'hear', 'hearing': 'hear',
    'play': 'play', 'plays': 'play', 'played': 'play', 'playing': 'play',
    'run': 'run', 'runs': 'run', 'ran': 'run', 'running': 'run',
    'move': 'move', 'moves': 'move', 'moved': 'move', 'moving': 'move',
    'live': 'live', 'lives': 'live', 'lived': 'live', 'living': 'live',
    'believe': 'believe', 'believes': 'believe', 'believed': 'believe', 'believing': 'believe',
    'bring': 'bring', 'brings': 'bring', 'brought': 'bring', 'bringing': 'bring',
    'happen': 'happen', 'happens': 'happen', 'happened': 'happen', 'happening': 'happen',
    'write': 'write', 'writes': 'write', 'wrote': 'write', 'written': 'write', 'writing': 'write',
    'provide': 'provide', 'provides': 'provide', 'provided': 'provide', 'providing': 'provide',
    'sit': 'sit', 'sits': 'sit', 'sat': 'sit', 'sitting': 'sit',
    'stand': 'stand', 'stands': 'stand', 'stood': 'stand', 'standing': 'stand',
    'lose': 'lose', 'loses': 'lose', 'lost': 'lose', 'losing': 'lose',
    'pay': 'pay', 'pays': 'pay', 'paid': 'pay', 'paying': 'pay',
    'meet': 'meet', 'meets': 'meet', 'met': 'meet', 'meeting': 'meet',
    'include': 'include', 'includes': 'include', 'included': 'include', 'including': 'include',
    'continue': 'continue', 'continues': 'continue', 'continued': 'continue', 'continuing': 'continue',
    'set': 'set', 'sets': 'set', 'setting': 'set',
    'learn': 'learn', 'learns': 'learn', 'learned': 'learn', 'learning': 'learn',
    'change': 'change', 'changes': 'change', 'changed': 'change', 'changing': 'change',
    'lead': 'lead', 'leads': 'lead', 'led': 'lead', 'leading': 'lead',
    'understand': 'understand', 'understands': 'understand', 'understood': 'understand', 'understanding': 'understand',
    'watch': 'watch', 'watches': 'watch', 'watched': 'watch', 'watching': 'watch',
    'follow': 'follow', 'follows': 'follow', 'followed': 'follow', 'following': 'follow',
    'stop': 'stop', 'stops': 'stop', 'stopped': 'stop', 'stopping': 'stop',
    'create': 'create', 'creates': 'create', 'created': 'create', 'creating': 'create',
    'speak': 'speak', 'speaks': 'speak', 'spoke': 'speak', 'spoken': 'speak', 'speaking': 'speak',
    'read': 'read', 'reads': 'read', 'reading': 'read',
    'grow': 'grow', 'grows': 'grow', 'grew': 'grow', 'grown': 'grow', 'growing': 'grow',
    'open': 'open', 'opens': 'open', 'opened': 'open', 'opening': 'open',
    'walk': 'walk', 'walks': 'walk', 'walked': 'walk', 'walking': 'walk',
    'win': 'win', 'wins': 'win', 'won': 'win', 'winning': 'win',
    'offer': 'offer', 'offers': 'offer', 'offered': 'offer', 'offering': 'offer',
    'remember': 'remember', 'remembers': 'remember', 'remembered': 'remember', 'remembering': 'remember',
    'consider': 'consider', 'considers': 'consider', 'considered': 'consider', 'considering': 'consider',
    'appear': 'appear', 'appears': 'appear', 'appeared': 'appear', 'appearing': 'appear',
    'buy': 'buy', 'buys': 'buy', 'bought': 'buy', 'buying': 'buy',
    'wait': 'wait', 'waits': 'wait', 'waited': 'wait', 'waiting': 'wait',
    'serve': 'serve', 'serves': 'serve', 'served': 'serve', 'serving': 'serve',
    'die': 'die', 'dies': 'die', 'died': 'die', 'dying': 'die',
    'send': 'send', 'sends': 'send', 'sent': 'send', 'sending': 'send',
    'expect': 'expect', 'expects': 'expect', 'expected': 'expect', 'expecting': 'expect',
    'build': 'build', 'builds': 'build', 'built': 'build', 'building': 'build',
    'stay': 'stay', 'stays': 'stay', 'stayed': 'stay', 'staying': 'stay',
    'fall': 'fall', 'falls': 'fall', 'fell': 'fall', 'fallen': 'fall', 'falling': 'fall',
    'cut': 'cut', 'cuts': 'cut', 'cutting': 'cut',
    'reach': 'reach', 'reaches': 'reach', 'reached': 'reach', 'reaching': 'reach',
    'kill': 'kill', 'kills': 'kill', 'killed': 'kill', 'killing': 'kill',
    'remain': 'remain', 'remains': 'remain', 'remained': 'remain', 'remaining': 'remain',
    'suggest': 'suggest', 'suggests': 'suggest', 'suggested': 'suggest', 'suggesting': 'suggest',
    'raise': 'raise', 'raises': 'raise', 'raised': 'raise', 'raising': 'raise',
    'pass': 'pass', 'passes': 'pass', 'passed': 'pass', 'passing': 'pass',
    'sell': 'sell', 'sells': 'sell', 'sold': 'sell', 'selling': 'sell',
    'require': 'require', 'requires': 'require', 'required': 'require', 'requiring': 'require',
    'report': 'report', 'reports': 'report', 'reported': 'report', 'reporting': 'report',
    'decide': 'decide', 'decides': 'decide', 'decided': 'decide', 'deciding': 'decide',
    'pull': 'pull', 'pulls': 'pull', 'pulled': 'pull', 'pulling': 'pull',
    'turn': 'turn', 'turns': 'turn', 'turned': 'turn', 'turning': 'turn',
    'point': 'point', 'points': 'point', 'pointed': 'point', 'pointing': 'point',
    'hit': 'hit', 'hits': 'hit', 'hitting': 'hit',
    'train': 'train', 'trains': 'train', 'trained': 'train', 'training': 'train',
    'fly': 'fly', 'flies': 'fly', 'flew': 'fly', 'flown': 'fly', 'flying': 'fly',
    'push': 'push', 'pushes': 'push', 'pushed': 'push', 'pushing': 'push',
    'break': 'break', 'breaks': 'break', 'broke': 'break', 'broken': 'break', 'breaking': 'break',
    'enter': 'enter', 'enters': 'enter', 'entered': 'enter', 'entering': 'enter',
    'add': 'add', 'adds': 'add', 'added': 'add', 'adding': 'add',
    'spend': 'spend', 'spends': 'spend', 'spent': 'spend', 'spending': 'spend',
}

def lemmatize_word(word):
    """Lemmatize a single word. Conservative: handle irregulars and clear plurals."""
    if not word or len(word) <= 2:
        return word
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    # Handle clear plural patterns (in order of specificity)
    if word.endswith('s') and not word.endswith('ss'):
        if word.endswith('ies') and len(word) > 4:
            return word[:-3] + 'y'
        if word.endswith('ches'):
            return word[:-2]
        if word.endswith('shes'):
            return word[:-2]
        if word.endswith('s') and not word.endswith('es'):
            return word[:-1]
        # For 'es' endings, only strip if it's a clear sibilant plural
        if word.endswith('xes'):
            return word[:-2]
        if word.endswith('zes'):
            return word[:-2]
        if word.endswith('oes'):
            return word[:-2]
        if word.endswith('ves'):
            return word[:-3] + 'fe'
        if word.endswith('ses'):
            # Only strip 'es' if preceded by sibilant consonant
            if len(word) > 3 and word[-4] in 'sxz':
                return word[:-2]
            return word[:-1]  # just strip s
    return word

def lemmatize_text(text):
    return ' '.join(lemmatize_word(w) for w in text.split())

def normalize_and_lemmatize(text):
    return lemmatize_text(normalize_text(text))

def split_path(path):
    return [p.strip() for p in path.split(' > ') if p.strip()]

def load_source(path, source_name):
    df = pd.read_csv(path)
    if 'category_path' not in df.columns:
        raise ValueError(f"{path} missing category_path")
    df = df[['category_path']].copy()
    df['source'] = source_name
    df = df[df['category_path'].notna() & (df['category_path'].astype(str).str.strip() != '')]
    df['category_path'] = df['category_path'].astype(str).str.strip()
    df = df.drop_duplicates(subset=['category_path']).reset_index(drop=True)
    return df

def remove_prefix_paths_fast(paths):
    """Keep only leaf paths (no path is a strict prefix of another)."""
    sorted_paths = sorted(set(paths))
    result = []
    for i, p in enumerate(sorted_paths):
        is_prefix = False
        if i + 1 < len(sorted_paths):
            if sorted_paths[i+1].startswith(p + ' > '):
                is_prefix = True
        if not is_prefix:
            result.append(p)
    return result
