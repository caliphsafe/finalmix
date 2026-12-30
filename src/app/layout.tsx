import type { Metadata } from 'next';
import './globals.css';
import './cloud.css';
import './cloud-v41.css';
import './cloud-v42.css';
import './cloud-ux.css';
export const metadata:Metadata={title:'FINAL MIX — Audio Engineering by 43DOU',description:'A private cloud audio engineering workspace. Analyze, mix, master, compare and export your music with stem-based audio processing and measured engineering reports.',robots:{index:true,follow:true}};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>;}
