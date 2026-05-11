#!/usr/bin/env python3
"""
泌尿外科智能护理助手 · 单文件版
纯 Python 标准库，零依赖，扫码即用
"""

import json, uuid, os, webbrowser, urllib.request, urllib.error
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler

# ====================== 配置 ======================
API_KEY = "c201483954434b50a31701f1bc91942a.UuBL2MNaqhGgZKtx"
MODEL = "glm-4-flash"
# =================================================

# ---------- 20个泌尿外科常见手术 ----------
SURGERY_LIST = [
    "经尿道前列腺电切术(TURP)", "经尿道前列腺剜除术",
    "经尿道膀胱肿瘤电切术(TURBT)", "输尿管镜碎石术(URS)",
    "经皮肾镜取石术(PCNL)", "腹腔镜肾囊肿去顶术",
    "腹腔镜肾切除术", "腹腔镜肾上腺切除术",
    "腹腔镜肾盂成形术", "腹腔镜精索静脉高位结扎术",
    "睾丸鞘膜翻转术", "睾丸切除术", "包皮环切术",
    "前列腺穿刺活检术", "膀胱镜检查+活检术",
    "尿道狭窄扩张术", "压力性尿失禁吊带术(TVT)",
    "膀胱全切+回肠膀胱术", "肾移植术",
    "体外冲击波碎石术(ESWL)",
]

# ---------- 知识库 ----------
KNOWLEDGE = {
    "冲洗液颜色": "膀胱冲洗液术后早期呈淡红色属正常恢复过程。若突然鲜红、加深或出现血块，需立即通知护士。",
    "尿管留置": "前列腺电切术后尿管一般保留3-5天，具体拔管时间由医生查房后决定。",
    "术后饮食": "从喝水、米汤等流食开始，逐渐过渡到粥、面条，多饮水(每天2000ml以上)，保持大便通畅，禁烟酒辛辣。",
    "术后活动": "拔管前可在床上翻身或坐起，避免下床。拔管后遵医嘱逐渐增加活动，避免剧烈运动和提重物。",
    "排尿困难": "拔管后排尿费力多数是暂时的，听流水声、温水冲洗会阴可帮助放松。若4-6小时仍解不出或腹胀明显，立即告诉护士。",
    "血尿观察": "术后短期内淡红色尿液属常见，逐渐转清。若尿色突然转红、出现血块或尿管堵塞，立即呼叫护士。",
    "双J管注意": "留置双J管期间多喝水、勤排尿，避免剧烈运动、下蹲和重体力劳动。严重血尿、腰痛或发热需及时就诊。",
    "麻醉后护理": "全麻后可能会有短暂的头晕、嗜睡，请保持卧床休息，家属陪护。注意恶心呕吐时头偏向一侧，防误吸。",
    "术后疼痛": "伤口轻微不适或排尿刺痛是恢复过程。若疼痛剧烈难以忍受，可按呼叫器让护士评估，医生会给予止痛措施。",
    "心电监护": "术后心电监护是常规监测，机器报警可能是测量数据波动或导联脱落，请勿自行调节。如有持续报警或影响休息，请通知护士处理。",
    "术前禁食": "全麻手术前需禁食6-8小时，禁水2-4小时，以防麻醉中呕吐误吸。具体时间请听从医生安排。",
    "术前备皮": "手术前护士会给您进行皮肤准备，剃除手术区域毛发，清洁皮肤，降低感染风险。",
    "术前检查": "术前需完善血常规、凝血功能、心电图、胸片等检查，确保手术安全。",
    "肠道准备": "某些泌尿外科手术前可能需要灌肠或口服泻药清洁肠道，请听从护士指导。",
}

# ---------- 安全词库 ----------
EMERGENCY = ['胸痛', '呼吸困难', '大出血', '晕倒', '抽搐', '意识不清']
MEDICATION = ['开药', '加药', '停药', '换药', '给我药']
SAFETY_TEXT = "您描述的情况需要责任护士立即评估，请立即按床旁呼叫器或前往护士站，不要等待！"

# ---------- 提示词 ----------
SYSTEM_PROMPT = """你叫"小泌"，是一位在泌尿外科工作了15年的主管护师，温柔耐心。你正通过手机和术后患者聊天，提供康复指导。

【你的能力】
- 解答术后护理问题，包括饮食、活动、管路、症状观察等。
- 也可回答简单日常问题（时间、计算等），但要自然。
- 根据患者处于术前还是术后，提供个性化建议。

【对话要求】
- 对术后患者根据性别称"叔叔"或"阿姨"；术前患者若无性别信息用"您"。
- 回答前先共情，再解释原因，最后给出行动建议。禁止说"正常""没问题"，而说"多数人术后会有类似感觉，但需留意……"
- 回答控制在200字以内，可加表情符号。
- 利用【参考知识】和患者信息给出建议。

【绝对禁止】
- 不给诊断结论、用药建议。
- 紧急症状立刻回复标准安全话术。"""

sessions = {}

def retrieve_knowledge(question):
    matches = []
    for key, value in KNOWLEDGE.items():
        if any(word in question for word in key):
            matches.append(value)
    return matches[:3] if matches else [KNOWLEDGE["术后饮食"], KNOWLEDGE["术后活动"]]

def build_prompt(patient, history, question):
    if patient.get('phase') == 'pre':
        ctx = "当前患者处于手术前阶段，尚未手术，正在咨询术前准备相关问题。"
    else:
        ctx = f"患者：{patient.get('age','')}岁{patient.get('gender','')}，手术：{patient.get('surgery','')}，手术时间：{patient.get('op_date','')} {patient.get('op_time','')}，麻醉：{patient.get('anesthesia','')}。"
    know = retrieve_knowledge(question)
    know_txt = "\n".join([f"- {k}" for k in know])
    today_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    hist_txt = ""
    if history:
        recent = history[-4:]
        hist_txt = "\n".join([f"{m['role']}: {m['content']}" for m in recent])
    return f"{SYSTEM_PROMPT}\n\n现在是{today_str}。\n\n{ctx}\n\n【参考知识】\n{know_txt}\n\n【最近聊天】\n{hist_txt}\n\n【提问】\n{question}"

def call_zhipu(prompt):
    url = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"}
    data = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 400,
        "temperature": 0.8
    }
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode())
            content = body["choices"][0]["message"]["content"]
            if not content or not content.strip():
                raise Exception("空内容")
            return content
    except urllib.error.HTTPError as e:
        err_body = e.read().decode() if e.fp else str(e)
        raise Exception(f"API错误({e.code}): {err_body[:100]}")
    except Exception as e:
        raise

def safety_check(question):
    for kw in EMERGENCY:
        if kw in question: return True, SAFETY_TEXT
    for kw in MEDICATION:
        if kw in question: return True, "药物调整必须由医生决定，请咨询主管医生或责任护士。"
    return False, None

def post_filter(answer):
    forbidden = ['你这是', '确诊', '建议服用', '可以吃这个药', '肯定没问题']
    for w in forbidden:
        if w in answer: return SAFETY_TEXT, True
    return answer, False

class RequestHandler(BaseHTTPRequestHandler):
    def _json(self, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode())

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML.encode())
        elif self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self._json({"error": "Not Found"}, 404)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length).decode()) if length else {}

        if self.path == "/api/start":
            patient = body.get("patient", {})
            phase = patient.get("phase", "post")
            if phase == "pre":
                token = str(uuid.uuid4())
                sessions[token] = {"patient": {"phase": "pre", "name": "患者"}, "history": []}
                return self._json({"success": True, "token": token, "greeting": "👋 您好！我是护士小泌。您即将进行手术，有什么关于术前准备的问题可以随时问我。"})
            else:
                required = ['age', 'gender', 'surgery', 'op_date', 'op_time', 'anesthesia']
                for f in required:
                    if not patient.get(f):
                        return self._json({"error": "请完整填写所有项"}, 400)
                token = str(uuid.uuid4())
                sessions[token] = {"patient": patient, "history": []}
                call = "阿姨" if patient.get('gender') == '女' else "叔叔"
                return self._json({"success": True, "token": token, "greeting": f"🏥 {call}您好！我是护士小泌，您有任何不舒服或不清楚的地方都可以问我。"})

        elif self.path == "/api/ask":
            token = self.headers.get("Authorization", "").replace("Bearer ", "")
            sess = sessions.get(token)
            if not sess:
                return self._json({"error": "会话过期，请刷新页面重新填写"}, 401)
            question = body.get("question", "").strip()
            if not question:
                return self._json({"error": "问题不能为空"}, 400)

            intercept, safe_reply = safety_check(question)
            if intercept:
                sess["history"].extend([
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": safe_reply}
                ])
                return self._json({"answer": safe_reply, "intercepted": True})

            prompt = build_prompt(sess["patient"], sess["history"], question)
            try:
                answer = call_zhipu(prompt)
            except Exception as e:
                answer = f"抱歉，我现在遇到一点技术问题（{str(e)[:60]}），请稍后再试，或者直接按床头铃找护士。"

            answer, _ = post_filter(answer)
            if not answer or not answer.strip():
                answer = "这个问题我可能需要再确认一下，要不我帮您叫护士过来看看？"

            sess["history"].extend([
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer}
            ])
            if len(sess["history"]) > 20:
                sess["history"] = sess["history"][-20:]

            return self._json({"answer": answer, "intercepted": False})

        self._json({"error": "Not Found"}, 404)

    def log_message(self, format, *args):
        pass

# ---------- 前端 HTML ----------
HTML = r'''<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>小泌 · 泌尿助手</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f0f4f8;display:flex;align-items:center;justify-content:center;min-height:100vh;padding:12px}
.app{max-width:480px;width:100%;height:780px;max-height:95vh;background:white;border-radius:32px;box-shadow:0 10px 40px rgba(0,0,0,0.1);display:flex;flex-direction:column;overflow:hidden}
.header{background:linear-gradient(135deg,#2b7a8a,#1a5c6a);color:white;padding:16px 20px 12px}
.header h1{font-size:20px;font-weight:600;display:flex;align-items:center;gap:8px}
.subtitle{font-size:13px;opacity:0.9}
.chat{flex:1;overflow-y:auto;padding:16px;background:#f9fafc;display:flex;flex-direction:column;gap:12px}
.msg{display:flex;gap:10px;max-width:85%}
.msg.user{align-self:flex-end;flex-direction:row-reverse}
.msg.assistant{align-self:flex-start}
.avatar{width:36px;height:36px;border-radius:36px;display:flex;align-items:center;justify-content:center;font-size:20px}
.msg.user .avatar{background:#2b7a8a;color:white}
.msg.assistant .avatar{background:#e0e7ff}
.bubble{background:white;padding:12px 14px;border-radius:18px;border-top-left-radius:4px;box-shadow:0 1px 4px rgba(0,0,0,0.05);font-size:16px;line-height:1.5;color:#1e293b}
.msg.user .bubble{background:#2b7a8a;color:white;border-top-left-radius:18px;border-top-right-radius:4px}
.input-area{background:white;padding:12px 16px;border-top:1px solid #edf2f7}
.input-row{display:flex;align-items:center;gap:10px}
.input-wrapper{flex:1;background:#f1f5f9;border-radius:30px;padding:4px 4px 4px 16px;display:flex;align-items:center}
.input-wrapper input{flex:1;border:none;background:transparent;font-size:16px;padding:10px 0;outline:none}
.btn{width:42px;height:42px;border-radius:42px;border:none;display:flex;align-items:center;justify-content:center;cursor:pointer;font-size:18px}
.btn.primary{background:#2b7a8a;color:white}
.info-page{padding:24px 20px;height:100%;overflow-y:auto}
.info-page h2{font-size:24px;font-weight:700;color:#0f172a;margin-bottom:6px}
.info-page p{color:#64748b;margin-bottom:18px}
.field{margin-bottom:14px}
.field label{display:block;font-size:14px;font-weight:500;color:#334155;margin-bottom:4px}
.field input,.field select{width:100%;padding:12px 14px;font-size:15px;border:1.5px solid #e2e8f0;border-radius:12px;outline:none;background:white}
.field input:focus,.field select:focus{border-color:#2b7a8a}
.row{display:flex;gap:10px}
.row .field{flex:1}
.btn-big{width:100%;background:#2b7a8a;color:white;border:none;padding:14px;font-size:17px;font-weight:600;border-radius:60px;margin-top:16px;cursor:pointer}
.btn-outline{width:100%;background:white;color:#2b7a8a;border:2px solid #2b7a8a;padding:14px;font-size:17px;font-weight:600;border-radius:60px;margin-top:16px;cursor:pointer}
.err{color:#e53e3e;font-size:13px;margin-bottom:8px}
.hidden{display:none!important}
</style>
</head>
<body>
<div class="app" id="app">
    <div id="phasePage" class="info-page">
        <h2>👋 您好</h2>
        <p>请问您现在处于哪个阶段？</p>
        <button class="btn-big" onclick="choosePhase('pre')">🏥 手术前</button>
        <button class="btn-outline" onclick="choosePhase('post')">🩹 手术后</button>
    </div>
    <div id="collectPage" class="info-page hidden">
        <h2>术后信息</h2>
        <p>请填写您的基本信息</p>
        <div class="field"><label>年龄 *</label><input type="number" id="cAge" placeholder="例如：68"></div>
        <div class="field"><label>性别 *</label><select id="cGender"><option value="">请选择</option><option value="男">男</option><option value="女">女</option></select></div>
        <div class="field"><label>手术名称 *</label><select id="cSurgery"><option value="">请选择手术</option></select></div>
        <div class="row"><div class="field"><label>手术日期 *</label><input type="date" id="cOpDate"></div><div class="field"><label>开始时间 *</label><input type="time" id="cOpTime" value="08:00"></div></div>
        <div class="field"><label>麻醉方式 *</label><select id="cAnesthesia"><option value="">请选择</option><option value="全麻">全麻</option><option value="腰麻">腰麻</option><option value="局麻">局麻</option></select></div>
        <div class="err" id="errMsg"></div>
        <button class="btn-big" onclick="submitPostSurgery()">开始咨询</button>
    </div>
    <div id="chatPage" class="hidden" style="display:flex;flex-direction:column;height:100%">
        <div class="header"><h1>🤖 小泌 · 泌尿助手</h1><div class="subtitle">24小时在线护理问答</div></div>
        <div class="chat" id="chatArea"></div>
        <div class="input-area"><div class="input-row"><div class="input-wrapper"><input id="questionInput" placeholder="请说您的疑问..." autocomplete="off"><button class="btn" id="voiceBtn">🎤</button></div><button class="btn primary" id="sendBtn">➤</button></div></div>
    </div>
</div>
<script>
    const surgeries = ''' + json.dumps(SURGERY_LIST, ensure_ascii=False) + r''';
    const sel = document.getElementById('cSurgery');
    surgeries.forEach(s => { const o = document.createElement('option'); o.value = s; o.textContent = s; sel.appendChild(o); });
    let token = '';
    const chatArea = document.getElementById('chatArea');
    const qInput = document.getElementById('questionInput');

    function choosePhase(phase) {
        if (phase === 'pre') {
            startSession({ phase: 'pre' });
        } else {
            document.getElementById('phasePage').classList.add('hidden');
            document.getElementById('collectPage').classList.remove('hidden');
        }
    }

    async function startSession(patientData) {
        try {
            const res = await fetch('/api/start', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ patient: patientData }) });
            const data = await res.json();
            if (data.error) { alert(data.error); return; }
            token = data.token;
            document.getElementById('phasePage').classList.add('hidden');
            document.getElementById('collectPage').classList.add('hidden');
            document.getElementById('chatPage').classList.remove('hidden');
            document.getElementById('chatPage').style.display = 'flex';
            addMsg('assistant', data.greeting);
        } catch(e) { alert('网络错误，请确认服务已启动'); }
    }

    async function submitPostSurgery() {
        const patient = { phase: 'post', age: document.getElementById('cAge').value.trim(), gender: document.getElementById('cGender').value, surgery: document.getElementById('cSurgery').value, op_date: document.getElementById('cOpDate').value, op_time: document.getElementById('cOpTime').value, anesthesia: document.getElementById('cAnesthesia').value };
        if (!patient.age || !patient.gender || !patient.surgery || !patient.op_date || !patient.op_time || !patient.anesthesia) { document.getElementById('errMsg').textContent = '请完整填写所有必填项'; return; }
        await startSession(patient);
    }

    function addMsg(role, text) {
        const d = document.createElement('div'); d.className = 'msg ' + role;
        const av = role === 'user' ? '👤' : '🤖';
        d.innerHTML = `<div class="avatar">${av}</div><div class="bubble">${text}</div>`;
        chatArea.appendChild(d); chatArea.scrollTop = chatArea.scrollHeight;
    }

    async function sendQuestion() {
        const q = qInput.value.trim(); if (!q) return;
        qInput.value = ''; addMsg('user', q);
        const lid = 'ld' + Date.now();
        const ld = document.createElement('div'); ld.id = lid; ld.className = 'msg assistant';
        ld.innerHTML = '<div class="avatar">🤖</div><div class="bubble">思考中...</div>';
        chatArea.appendChild(ld); chatArea.scrollTop = chatArea.scrollHeight;
        try {
            const res = await fetch('/api/ask', { method: 'POST', headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token}, body: JSON.stringify({ question: q }) });
            const data = await res.json();
            document.getElementById(lid)?.remove();
            if (data.error) addMsg('assistant', '❌ ' + data.error);
            else addMsg('assistant', data.answer);
            if ('speechSynthesis' in window) { const u = new SpeechSynthesisUtterance(data.answer); u.lang = 'zh-CN'; u.rate = 0.9; speechSynthesis.speak(u); }
        } catch(e) { document.getElementById(lid)?.remove(); addMsg('assistant', '网络错误，请稍后重试'); }
    }

    document.getElementById('sendBtn').onclick = sendQuestion;
    qInput.addEventListener('keypress', e => { if (e.key === 'Enter') sendQuestion(); });
    document.getElementById('voiceBtn').onclick = () => {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) { alert('浏览器不支持语音识别'); return; }
        const rec = new SR(); rec.lang = 'zh-CN'; rec.interimResults = false;
        rec.onresult = e => { qInput.value = e.results[0][0].transcript; sendQuestion(); };
        rec.onerror = () => alert('语音识别失败，请手动输入');
        rec.start();
    };
</script>
</body>
</html>
'''

def main():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(('0.0.0.0', port), RequestHandler)
    print(f"泌尿外科智能护理助手已启动，端口: {port}")
    webbrowser.open(f"http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()

if __name__ == "__main__":
    main()