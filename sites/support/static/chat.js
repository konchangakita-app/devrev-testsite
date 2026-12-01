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
    const response = await fetch("/support/chat");
    if (current !== generation) return;
    if (response.status === 401) {
      window.location.assign("/support/");
      return;
    }
    if (!response.ok) throw new Error();
    const turns = await response.json();
    if (current !== generation) return;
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
      send.disabled = submitting || pending;
      clearTimeout(poll);
      poll = setTimeout(refresh, pending ? 1200 : 8000);
    }
  }
}

composer.addEventListener("submit", async event => {
  event.preventDefault();
  if (submitting || pending) return;
  submitting = true;
  send.disabled = true;
  status.textContent = "送信しています…";
  delete status.dataset.pollError;
  clearTimeout(poll);
  generation++;
  const submitted = message.value;
  try {
    const response = await fetch(composer.action, {method: "POST", body: new FormData(composer)});
    if (response.status === 401) {
      window.location.assign("/support/");
      return;
    }
    if (!response.ok) {
      status.textContent = response.status === 409 ? "前の返答を待ってから送信してください。" : "送信できませんでした。";
    } else {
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
