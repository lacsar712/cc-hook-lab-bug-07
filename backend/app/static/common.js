const 投递台 = {
  async getJSON(url, opt) {
    const r = await fetch(url, opt);
    if (r.status === 401) { location.href = '/login'; throw new Error('未登录'); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.错误 || data.error || r.statusText);
    return data;
  },
  async postJSON(url, body) {
    return this.getJSON(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
  },
  安全文本(s) {
    const d = document.createElement('div');
    d.textContent = s == null ? '' : String(s);
    return d.innerHTML;
  },
  徽章(状态) {
    const span = document.createElement('span');
    span.className = '徽章 ' + (状态 || '');
    span.textContent = 状态 || '—';
    return span;
  },
  行(html) {
    const tr = document.createElement('tr');
    tr.innerHTML = html;
    return tr;
  },
  空态(msg) { return msg || '暂无数据'; },
  优先级序: { '紧急': 0, '高': 1, '普通': 2, '低': 3 },
  按优先级排(rows) {
    return (rows || []).slice().sort((a, b) => {
      const da = this.优先级序[a.优先级] ?? 2;
      const db = this.优先级序[b.优先级] ?? 2;
      if (da !== db) return da - db;
      return String(a.入队时 || '').localeCompare(String(b.入队时 || ''));
    });
  },
  async 刷优先级芯片() {
    const el = document.getElementById('prio-chip');
    if (!el) return;
    try {
      const s = await this.getJSON('/api/prio/看板');
      const 对齐 = s.aligned === true;
      el.textContent = 对齐 ? ('调度已亮 · ' + (s.active_read || '')) : ('忽略优先 · ' + (s.active_read || 'old_track'));
      el.classList.remove('亮', '坏');
      el.classList.add(对齐 ? '亮' : '坏');
      el.dataset.title = s.title || '重试调度忽略优先级';
    } catch (e) {
      el.textContent = '优先级看板不可读';
      el.classList.add('坏');
    }
  },
};
