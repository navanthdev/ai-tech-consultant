import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({plugins:[react()],server:{port:5173,strictPort:true,proxy:Object.fromEntries([['knowledge',8081],['inbox',3000],['meeting',8083]].map(([name,port])=>['/api/'+name,{target:`http://127.0.0.1:${port}`,changeOrigin:true,timeout:0,proxyTimeout:0,rewrite:path=>path.replace('/api/'+name,'')}]))}});
