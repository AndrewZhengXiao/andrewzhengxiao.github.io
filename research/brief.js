
;(() => {
  document.querySelectorAll('.guide').forEach(root => {
    const one = q => root.querySelector(q), all = q => [...root.querySelectorAll(q)];
    const scripts = all('.script'), langs = all('[data-lang]');
    function language(lang) {
      scripts.forEach(p => {p.hidden = p.lang !== lang;});
      langs.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.lang === lang)));
    }
    langs.forEach(b => b.addEventListener('click', () => language(b.dataset.lang)));
    language('zh');
    let timer;
    const notify = text => {
      const toast=one('.guide-toast');
      clearTimeout(timer);
      toast.textContent=text;
      toast.hidden=false;
      timer=setTimeout(()=>{toast.hidden=true;},3400);
    };
    all('[data-copy]').forEach(button => button.addEventListener('click',async () => {
      const p=one(button.dataset.copy==='first'?'.first-line p':'.script:not([hidden])');
      const text=p.textContent.replace(/^“|”$/g,'');
      try {
        await navigator.clipboard.writeText(text);
        notify('已复制，可以粘贴到访谈提纲中');
      } catch {
        const selection = window.getSelection(), range=document.createRange();
        range.selectNodeContents(p);
        if (p.textContent !== text) {
          range.setStart(p.firstChild,1);
          range.setEnd(p.firstChild,p.textContent.length-1);
        }
        selection.removeAllRanges();
        selection.addRange(range);
        let copied=false;
        try {copied=document.execCommand('copy');} catch {}
        if (copied) selection.removeAllRanges();
        notify(copied?'已复制':'已选中文字，请用系统复制功能');
      }
    }));
    const input=one('input[type=search]'), filters=all('.filterbox button'), rows=all('.idea');
    const count=one('output'),empty=one('.no-match');
    let status='';
    const normalize = s=>s.toLowerCase().normalize('NFKC').replace(/\s+/g,'');
    function filter() {
      const term=normalize(input.value);
      let n=0;
      rows.forEach(el=>{
        el.hidden=!!(status && status!==el.dataset.status) || !normalize(el.textContent).includes(term);
        if (!el.hidden) n++;
        if (el.hidden || !term) el.open=false;
        else el.open=!normalize(el.querySelector('summary').textContent).includes(term);
      });
      count.textContent=n+' / '+rows.length;
      empty.hidden=n>0;
      filters.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.status===status)));
    }
    const reset=()=>{input.value=status='';filter();};
    one('.no-match button').addEventListener('click',()=>{reset();input.focus();});
    filters.forEach(b=>b.addEventListener('click',()=>{status=b.dataset.status;filter();}));
    input.addEventListener('input',filter);
    document.querySelector('header .period select')?.addEventListener('change',reset);
    filter();
    root.classList.add('js');
  });
})();
