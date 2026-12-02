import { api } from "../api.js";
const { ref, onMounted, defineComponent } = Vue;
export function createInspectDesk() {
  return defineComponent({
    name: "InspectDesk",
    setup() {
      const items = ref([]);
      const rows = ref([]);
      const form = ref({ firing_id: 1, grade: "优等", qty: 10, note: "", mode: "formal", lock_key: "峰温检选互斥" });
      const msg = ref("");
      async function load() {
        const [lots, desk] = await Promise.all([api("/api/inspect"), api("/api/inspect/desk")]);
        items.value = lots.items || [];
        rows.value = desk.rows || [];
      }
      async function submit() {
        msg.value = "";
        try {
          await api("/api/locks/acquire", { method: "POST", body: { lock_key: "峰温检选互斥", ttl_seconds: 180 } });
          await api("/api/inspect", { method: "POST", body: form.value });
          await load();
        } catch (e) { msg.value = e.message; }
      }
      function pick(it) {
        form.value.firing_id = it.firing_id;
      }
      onMounted(load);
      return { items, rows, form, msg, submit, pick, load };
    },
    template: `
    <div class="panel">
      <h3>出窑检选</h3>
      <p class="muted">单一正式落库路径：峰温闭合校验与正式检选同事务提交，未闭合则零新增行。</p>
      <div class="row">
        <div><label>窑次ID</label><input type="number" v-model.number="form.firing_id" /></div>
        <div><label>等级</label><select v-model="form.grade"><option>优等</option><option>合格</option><option>次品</option><option>废品</option></select></div>
        <div><label>数量</label><input type="number" v-model.number="form.qty" /></div>
        <div><label>备注</label><input v-model="form.note" /></div>
        <div><label>&nbsp;</label><button class="primary" @click="submit">登记正式检选</button></div>
      </div>
      <p class="tag-bad" v-if="msg">{{ msg }}</p>
    </div>
    <div class="panel">
      <h3>待检窑次 · 峰温轴与优级章对照</h3>
      <p class="muted">可落级只看峰温闭合戳；对齐封存角标不顶替峰温轴闭合。</p>
      <table>
        <thead><tr><th>窑次ID</th><th>窑次号</th><th>封存</th><th>对齐封存</th><th>峰温轴</th><th>峰温</th><th>可落级</th><th>提示</th><th></th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.firing_id">
            <td>{{ r.firing_id }}</td><td>{{ r.run_no }}</td>
            <td :class="r.sealed ? 'tag-ok' : 'tag-bad'">{{ r.sealed ? '已封' : '未封' }}</td>
            <td :class="r.aligned_seal ? 'tag-ok' : 'tag-bad'">{{ r.aligned_seal ? '是' : '否' }}</td>
            <td :class="r.peak_closed ? 'tag-ok' : 'tag-bad'">{{ r.peak_closed ? '已闭合' : '未闭合' }}</td>
            <td>{{ r.peak_c ?? '—' }}</td>
            <td :class="r.can_land_grade ? 'tag-ok' : 'tag-bad'">{{ r.can_land_grade ? '可' : '禁' }}</td>
            <td class="muted">{{ r.status_text }}</td>
            <td><button class="ghost" @click="pick(r)">选此窑次</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <table>
        <thead><tr><th>ID</th><th>窑次</th><th>等级</th><th>数量</th><th>对齐封存</th><th>峰温闭合戳</th><th>操作者</th></tr></thead>
        <tbody>
          <tr v-for="it in items" :key="it.id">
            <td>{{ it.id }}</td><td>{{ it.run_no }}</td><td>{{ it.grade }}</td><td>{{ it.qty }}</td>
            <td :class="it.aligned_seal ? 'tag-ok' : 'tag-bad'">{{ it.aligned_seal ? '是' : '否' }}</td>
            <td class="muted">{{ it.peak_closed_at || '—' }}</td>
            <td>{{ it.operator }}</td>
          </tr>
        </tbody>
      </table>
    </div>`,
  });
}
