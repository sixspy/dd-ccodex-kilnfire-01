import { api } from "../api.js";
const { ref, onMounted, defineComponent } = Vue;
export function createAuditLog() {
  return defineComponent({
    name: "AuditLog",
    setup() {
      const items = ref([]);
      const onlyPeak = ref(false);
      async function load() { items.value = (await api("/api/audit?limit=200")).items || []; }
      onMounted(load);
      return { items, onlyPeak, load };
    },
    template: `
    <div class="panel">
      <h3>操作审计</h3>
      <div class="row">
        <div><label>筛峰温闭合相关</label><select v-model="onlyPeak"><option :value="false">全部</option><option :value="true">仅峰温/检选拦截</option></select></div>
        <div><label>&nbsp;</label><button class="ghost" @click="load">刷新</button></div>
      </div>
      <table>
        <thead><tr><th>时间</th><th>操作者</th><th>动作</th><th>实体</th><th>详情</th></tr></thead>
        <tbody>
          <tr v-for="it in items" :key="it.id" v-show="!onlyPeak || String(it.action).includes('peak') || String(it.action).includes('blocked')">
            <td>{{ it.created_at }}</td><td>{{ it.actor }}</td><td>{{ it.action }}</td><td>{{ it.entity }}</td><td class="muted">{{ it.detail }}</td>
          </tr>
        </tbody>
      </table>
    </div>`,
  });
}
