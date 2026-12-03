import React,{useState,useEffect,useRef} from 'react';
import {createRoot} from 'react-dom/client';
import {ApiError,todoApi} from './api.js';

const TITLE_MAX = 200;
const DELETED_MESSAGE = '이미 삭제된 항목입니다';

function App(){
 const [items,setItems]=useState([]),[title,setTitle]=useState('');
 const [error,setError]=useState(''),[loading,setLoading]=useState(true);
 const [submitting,setSubmitting]=useState(false),[pendingIds,setPendingIds]=useState(()=>new Set());
 const loadSeq=useRef(0),submittingRef=useRef(false);

 function setPending(id,on){setPendingIds(prev=>{const next=new Set(prev);on?next.add(id):next.delete(id);return next;});}

 async function load(){
  const seq=++loadSeq.current; // B11: 가장 최근 조회의 응답만 반영
  try{
   const data=await todoApi.list();
   if(seq!==loadSeq.current) return;
   if(!Array.isArray(data)) throw new ApiError(0,'목록을 불러오지 못했습니다');
   setItems(data);
  }catch(e){
   if(seq===loadSeq.current) setError(e.message);
  }finally{
   if(seq===loadSeq.current) setLoading(false);
  }
 }
 useEffect(()=>{load()},[]);

 async function add(e){
  e.preventDefault();
  if(!title.trim()||submittingRef.current) return; // B01, B11: 빈 제목·중복 제출 방지
  submittingRef.current=true;setSubmitting(true);
  try{
   await todoApi.create(title);
   setTitle('');setError(''); // B07: 성공했을 때만 입력값을 비운다
   await load();
  }catch(err){
   setError(err.message);
  }finally{
   submittingRef.current=false;setSubmitting(false);
  }
 }

 // 항목 단위 요청의 공통 처리: 진행 중 중복 실행 방지(B11), 성공 시 오류 해제, 404는 onNotFound, 그 밖은 오류 표시(B07)
 async function runForItem(t,action,onNotFound){
  setPending(t.id,true);
  try{
   await action();
   setError('');
  }catch(err){
   if(err.status===404) onNotFound();
   else setError(err.message);
  }finally{
   setPending(t.id,false);
  }
 }

 async function toggle(t){
  if(pendingIds.has(t.id)) return;
  await runForItem(t,async()=>{
   const row=await todoApi.update(t.id,{completed:!t.completed});
   setItems(prev=>prev.map(i=>i.id===row.id?row:i)); // B03: 서버가 돌려준 행으로 화면 갱신
  },()=>{setItems(prev=>prev.filter(i=>i.id!==t.id));setError(DELETED_MESSAGE);});
 }

 async function remove(t){
  if(pendingIds.has(t.id)) return;
  await runForItem(t,()=>todoApi.remove(t.id),()=>setError(DELETED_MESSAGE));
  await load();
 }

 return <main><h1>Legacy ToDo</h1>
  {error&&<p role="alert">{error}</p>}
  <form onSubmit={add}><input value={title} maxLength={TITLE_MAX} onChange={e=>setTitle(e.target.value)}/><button disabled={!title.trim()||submitting}>추가</button></form>
  {loading&&<p>불러오는 중…</p>}
  {items.map(t=><div key={t.id}><input type="checkbox" checked={t.completed} disabled={pendingIds.has(t.id)} onChange={()=>toggle(t)}/>{t.title}<button disabled={pendingIds.has(t.id)} onClick={()=>remove(t)}>삭제</button></div>)}
 </main>;
}
createRoot(document.getElementById('root')).render(<App/>);
