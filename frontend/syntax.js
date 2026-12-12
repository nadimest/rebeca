import Prism from 'prismjs/components/prism-core.js';
import 'prismjs/components/prism-python.js';
import 'prismjs/components/prism-yaml.js';
import 'prismjs/components/prism-toml.js';
import 'prismjs/components/prism-json.js';

Prism.manual = true;

function language(filename) {
  const extension = filename.split('.').pop().toLowerCase();
  return ({py: 'python', yaml: 'yaml', yml: 'yaml', toml: 'toml', json: 'json'})[extension] || 'text';
}

function append(parent, token) {
  if (typeof token === 'string') parent.append(document.createTextNode(token));
  else if (Array.isArray(token)) token.forEach(item => append(parent, item));
  else {
    const span = document.createElement('span');
    span.classList.add('token', token.type);
    for (const alias of [].concat(token.alias || [])) span.classList.add(alias);
    append(span, token.content);
    parent.append(span);
  }
}

function render(target, source, filename) {
  // Large/imported files keep the native editor responsive and readable.
  if (source.length > 200000 || /[^\n]{10000}/.test(source)) return false;
  const grammar = Prism.languages[language(filename)];
  const fragment = document.createDocumentFragment();
  // Never parse workflow source as HTML, including inside strings/comments.
  append(fragment, grammar ? Prism.tokenize(source, grammar) : source);
  if (source.endsWith('\n')) fragment.append(document.createTextNode(' '));
  target.replaceChildren(fragment);
  return true;
}

window.rebecaSyntax = {language, render};
