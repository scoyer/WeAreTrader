import { createApp } from 'vue'
import App from './App.vue'
import './style.css'
import { initStorageSync } from './lib/storageSync'

// 先从后端(~/.cache/wearetrader/config.db)拉取记录覆盖本地, 再挂载,
// 保证各组件 setup 时读到的 localStorage 就是最近一次保存的状态。
initStorageSync().finally(() => {
  createApp(App).mount('#app')
})
