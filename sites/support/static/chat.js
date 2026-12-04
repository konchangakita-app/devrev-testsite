const history = document.querySelector("#history");
const composer = document.querySelector("#composer");
const message = document.querySelector("#message");
const send = document.querySelector("#send");
const status = document.querySelector("#send-status");
let previous;
let pending = false;
let submitting = false;
let poll;
let generation = 0;
let nextSubmission;
let retry;

function entry(author, text, style) {
  const item = document.createElement("li");
  item.className = style;
  const label = document.createElement("strong");
  label.textContent = author;
  const body = document.createElement("p");
  body.textContent = text;
  item.append(label, body);
  return item;
}

async function refresh() {
  const current = ++generation;
  try {
    const query = new URLSearchParams();
    if (history.dataset.conversation) query.set("conversation", history.dataset.conversation);
    const response = await fetch("/support/chat?" + query);
    if (current !== generation) return;
    if (response.status === 401) {
      window.location.assign("/support/");
      return;
    }
    if (!response.ok) throw new Error();
    const turns = await response.json();
    if (current !== generation) return;
    nextSubmission = response.headers.get("X-Support-Chat-Submission");
    const snapshot = JSON.stringify(turns);
    pending = turns.some(turn => turn.state === "pending");
    if (snapshot !== previous) {
      previous = snapshot;
      const items = turns.flatMap(turn => [
        entry("あなた", turn.message, "outgoing"),
        turn.state === "pending"
          ? entry("サポート", "処理中です…", "incoming pending")
          : entry("サポート", turn.answer, turn.state === "failed" ? "incoming error" : "incoming")
      ]);
      history.replaceChildren(...(items.length ? items : [entry("", "まだ会話はありません。", "empty")]));
      history.scrollTop = history.scrollHeight;
    }
    if (status.dataset.pollError) {
      status.textContent = "";
      delete status.dataset.pollError;
    }
  } catch {
    if (current !== generation) return;
    if (previous === undefined || pending) {
      status.textContent = "履歴を取得できませんでした。再接続しています。";
      status.dataset.pollError = "true";
    }
  } finally {
    if (current === generation) {
      if (send) send.disabled = submitting || pending || !nextSubmission;
      clearTimeout(poll);
      if (!history.hasAttribute("data-read-only") || previous === undefined) {
        poll = setTimeout(refresh, pending ? 1200 : 8000);
      }
    }
  }
}

composer?.addEventListener("submit", async event => {
  event.preventDefault();
  if (submitting || pending || !nextSubmission) return;
  submitting = true;
  send.disabled = true;
  status.textContent = "送信しています…";
  delete status.dataset.pollError;
  clearTimeout(poll);
  generation++;
  const submitted = message.value;
  const submission = retry?.message === submitted ? retry.submission : nextSubmission;
  const body = new FormData(composer);
  body.set("submission", submission);
  retry = {message: submitted, submission};
  try {
    const response = await fetch(composer.action, {method: "POST", body});
    if (response.status === 401) {
      window.location.assign("/support/");
      return;
    }
    if (!response.ok) {
      if (response.status < 500) retry = undefined;
      const error = await response.json().catch(() => ({}));
      status.textContent = error.detail || "送信できませんでした。";
    } else {
      retry = undefined;
      if (message.value === submitted) message.value = "";
      pending = true;
      status.textContent = "";
    }
  } catch {
    status.textContent = "送信結果を取得できませんでした。履歴をご確認ください。";
  } finally {
    submitting = false;
    await refresh();
  }
});

refresh();
