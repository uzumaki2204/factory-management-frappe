// Mount next to the live Product picker, including on Desk-edited Web Pages.
window.mountQcKnowledge = function (picker, endpoint, ensureEpoch, translate) {
    'use strict';
    if (!picker) return;
    const t = key => translate('knowledge.' + key);
    function element(tag, text, className) {
        const node = document.createElement(tag);
        if (text) node.textContent = text;
        if (className) node.className = className;
        if (tag === 'button') node.type = 'button';
        return node;
    }
    const trigger = element('button', t('title'), 'qc-docs-trigger');
    const count = element('span');
    trigger.append(count);
    trigger.disabled = true;
    trigger.setAttribute('aria-haspopup', 'dialog');
    const label = document.querySelector(`label[for="${picker.id}"]`);
    (label || picker).before(trigger);
    const dialog = element('dialog', '', 'qc-docs');
    const header = element('div', '', 'qc-docs-heading');
    const heading = element('h2');
    heading.id = 'qc-docs-title';
    heading.tabIndex = -1;
    dialog.setAttribute('aria-labelledby', heading.id);
    const back = element('button', t('back'), 'btn btn-default');
    const close = element('button', t('close'), 'btn btn-default');
    const content = element('div', '', 'qc-docs-body');
    content.setAttribute('aria-live', 'polite');
    header.append(back, heading, close);
    dialog.append(header, content);
    document.body.append(dialog);

    let scope, sequence = 0, refresh, page = 0;
    function discard() {
        sequence++;
        clearTimeout(refresh);
        for (const video of content.querySelectorAll('video')) {
            video.pause();
            video.removeAttribute('src');
            video.load();
        }
        content.replaceChildren();
    }
    function renderArticle(data) {
        heading.textContent = data.title;
        const article = element('article');
        // Server permits formatting tags only, with no attributes or embedded resources.
        article.innerHTML = data.body;
        if (data.summary) content.append(element('p', data.summary, 'qc-docs-summary'));
        content.append(article);
        for (const file of data.files) {
            const figure = element('figure');
            const node = element(file.mime === 'application/pdf' ? 'iframe' : file.mime === 'video/mp4' ? 'video' : 'img');
            node.title = file.name;
            if (node.tagName === 'VIDEO') {
                node.controls = true;
                node.preload = 'metadata';
                node.playsInline = true;
            } else if (node.tagName === 'IMG') node.alt = file.name;
            node.src = file.url;
            figure.append(element('figcaption', file.name), node);
            content.append(figure);
        }
    }
    function renderList(data) {
        if (!data.items.length) content.append(element('p', t('empty')));
        for (const item of data.items) {
            const open = element('button', item.title, 'qc-docs-item');
            if (item.summary) open.append(element('small', item.summary));
            open.onclick = () => load({article: item.name});
            content.append(open);
        }
        function pageButton(key, offset) {
            const button = element('button', t(key), 'btn btn-default');
            button.onclick = () => load({offset});
            content.append(button);
        }
        if (page) pageButton('previous', Math.max(0, page - data.pageSize));
        if (page + data.items.length < data.total) pageButton('next', page + data.pageSize);
    }
    async function load(params, badge = false, renew = false) {
        if (!scope) return;
        if (!badge && !renew) {
            discard();
            back.hidden = !params.article;
            heading.textContent = `${t('title')} · ${picker.textContent}`;
            content.textContent = t('loading');
            heading.focus();
        }
        let current = ++sequence;
        try {
            const epoch = await ensureEpoch();
            if (current !== sequence) return;
            const response = await fetch(endpoint, {
                method: 'POST', credentials: 'omit', cache: 'no-store',
                headers: {'Content-Type': 'application/json', 'X-Factory-Data-Epoch': epoch},
                body: JSON.stringify({...scope, ...params})
            });
            if (!response.ok) throw new Error();
            const result = await response.json();
            if (current !== sequence || (!badge && !dialog.open)) return;
            const data = result.message ?? result;
            if (!params.article) {
                count.textContent = String(data.total);
                if (badge) return;
                page = params.offset;
                content.replaceChildren();
                renderList(data);
            } else {
                const videos = [...content.querySelectorAll('video')].map(v => ({src: v.title, time: v.currentTime, playing: !v.paused}));
                const scroll = content.scrollTop;
                discard();
                current = sequence;
                renderArticle(data);
                if (renew) {
                    content.scrollTop = scroll;
                    content.querySelectorAll('video').forEach((video, i) => {
                        if (videos[i]?.src !== video.title) return;
                        video.currentTime = videos[i].time;
                        if (videos[i].playing) video.play().catch(() => {});
                    });
                }
                refresh = setTimeout(() => load(params, false, true), (data.ttl - 30) * 1000);
            }
            if (!renew) content.scrollTop = 0;
        } catch {
            if (current !== sequence) return;
            count.textContent = '';
            if (badge) return;
            discard();
            heading.textContent = t('title');
            const retry = element('button', t('retry'), 'btn btn-default');
            retry.onclick = () => load(params);
            content.append(element('p', t('error')), retry);
        }
    }
    trigger.onclick = () => {
        dialog.showModal();
        load({offset: 0});
    };
    back.onclick = () => load({offset: page});
    close.onclick = () => dialog.close();
    dialog.onkeydown = event => {
        if (event.key === 'Escape') {
            event.preventDefault();
            dialog.close();
        }
    };
    dialog.onclose = () => { if (!dialog.open && content.hasChildNodes()) discard(); };
    window.addEventListener('pagehide', () => { dialog.close(); discard(); });
    window.addEventListener('online', () => { if (!dialog.open) load({offset: 0}, true); });
    return (id, product) => {
        if (scope?.id === id && scope?.product === product) return;
        discard();
        if (dialog.open) dialog.close();
        scope = id && product ? {id, product} : null;
        trigger.disabled = !scope;
        count.textContent = '';
        if (scope) load({offset: 0}, true);
    };
};