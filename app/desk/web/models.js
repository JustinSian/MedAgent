import { $, esc, ic, modal, toast } from "./common.js";

const names = {
  rules: "本地规则",
  ollama: "Ollama",
  openai: "OpenAI",
  deepseek: "DeepSeek",
  compatible: "兼容接口",
};

export function resetModel(s) {
  s.activeModel = s.models?.find((m) => m.id === s.default_model) || s.models?.[0];
  s.confirmedModel = null;
}
function label(m) {
  return m.remote ? names[m.provider] + " · " + m.label : m.label;
}
export function modelButton(s) {
  if (!s.activeModel) return "<small>药师可提问</small>";
  const m = s.activeModel;
  return `<button class="model-trigger" type="button" data-a="models" aria-label="选择规划模型" aria-haspopup="dialog" title="${esc(label(m))}"><i class="live"></i><span>${esc(label(m))}</span>${ic("down", 13)}</button>`;
}
export function modelHint(s) {
  return s.activeModel?.remote
    ? "问题可能发送到所选服务"
    : s.activeModel?.provider === "ollama"
      ? "本机规划 · 只读"
      : "本地规则 · 只读";
}
export function chooseModel(s) {
  modal(
    "选择规划模型",
    `<p class="model-intro">仅影响后续审方提问，保留当前对话。规则预审和人工复核流程不变。</p>
  <div class="model-options">${s.models
    .map(
      (
        m,
      ) => `<button data-a="use-model" data-v="${esc(m.id)}" aria-pressed="${m.id === s.activeModel.id}">
    ${ic(m.provider === "rules" ? "shield" : "spark", 19)}
    <span><strong>${esc(m.label)}</strong><small>${esc(m.provider === "rules" ? "无需模型，使用本地工具" : names[m.provider] + (m.model === m.label ? "" : " · " + m.model) + (m.remote ? " · 外部服务" : " · 本机"))}</small></span>
    ${m.id === s.activeModel.id ? ic("check", 19) : ""}</button>`,
    )
    .join("")}</div>
    <p class="hint">由部署者配置模型清单。新增模型请按 README 设置服务端环境变量并重启。请勿在问句中输入密钥或个人信息。</p>`,
  );
}
export function confirmRemote(m, send) {
  modal(
    "使用外部模型",
    `<p>选择 ${esc(label(m))} 后，规划工具时可能把本轮问题发送给外部服务，并产生 API 费用。请只使用合成示例。</p><p class="hint">系统不会附带整张处方或历史对话。后续切换到本地规则即可停止外部规划。</p>
  <div class="end"><button class="ghost" data-a="close">取消</button><button class="primary" data-a="accept-model" data-v="${esc(m.id)}">${send ? "同意并提问" : "确认切换"}</button></div>`,
  );
}
export function useModel(s, id, accepted) {
  const m = s.models.find((m) => m.id === id);
  if (!m) return;
  if (m.remote && !accepted && s.confirmedModel !== id) return confirmRemote(m, false);
  s.activeModel = m;
  s.confirmedModel = m.remote ? id : null;
  $("#modal").close();
  $(".model-trigger").outerHTML = modelButton(s);
  $("#ask small").textContent = modelHint(s);
  toast("已切换至 " + label(m));
}
