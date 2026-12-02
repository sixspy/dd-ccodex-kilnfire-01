import { api } from "../api.js";
const { ref, onMounted, defineComponent } = Vue;
export function createLockBoard() {
  return defineComponent({
    name: "LockBoard",
    setup() {
      const holders = ref([]);
      const traces = ref([]);
      const key = ref("峰温检选互斥");
      const msg = ref("");
      async function load() {
        const res = await api("/api/locks");
        holders.value = res.holders || [];
        traces.value = res.traces || [];
      }
      async function acquire() {
        msg.value = "";
        try {
          await api("/api/locks/acquire", { method: "POST", body: { lock_key: key.value, ttl_seconds: 120 } });
          await load();
        } catch (e) { msg.value = e.message; await load(); }
      }
      async function release() {
        msg.value = "";
        try {
          await api(`/api/locks/release?lock_key=${encodeURIComponent(key.value)}`, { method: "POST", body: {} });
          await load();
        } catch (e) { msg.value = e.message; }
      }
      onMounted(load);
      return { holders, traces, key, msg, load, acquire, release };
    },
    template: `
    <div class="panel">
      <h3>争用锁位</h3>
      <p class="muted">峰温检选互斥：落败方只留争用痕，正式检选位禁写第二笔。</p>
      <div class="row">
        <div><label>占位键</label><input v-model="key" /></div>
        <div><label>&nbsp;</label><button class="primary" @click="acquire">尝试占位</button></div>
        <div><label>&nbsp;</label><button class="ghost" @click="release">释放</button></div>
        <div><label>&nbsp;</label><button class="ghost" @click="load">刷新</button></div>
      </div>
      <p class="tag-bad" v-if="msg">{{ msg }}</p>
    </div>
    <div class="panel">
      <h3>当前持锁</h3>
      <table>
        <thead><tr><th>键</th><th>持锁人</th><th>代次</th><th>到期</th></tr></thead>
        <tbody>
          <tr v-for="h in holders" :key="h.lock_key">
            <td>{{ h.lock_key }}</td><td :class="h.lock_key === '峰温检选互斥' ? 'tag-ok' : ''">{{ h.holder }}</td>
            <td>{{ h.generation }}</td><td class="muted">{{ h.expires_at }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>争用痕</h3>
      <table>
        <thead><tr><th>时间</th><th>键</th><th>请求方</th><th>结果</th></tr></thead>
        <tbody>
          <tr v-for="t in traces" :key="t.id">
            <td>{{ t.created_at }}</td><td>{{ t.lock_key }}</td><td>{{ t.actor }}</td>
            <td :class="t.result === 'won' ? 'tag-ok' : 'tag-bad'">{{ t.result === 'won' ? '占位成功' : '落败·仅记痕' }}</td>
          </tr>
        </tbody>
      </table>
    </div>`,
  });
}
