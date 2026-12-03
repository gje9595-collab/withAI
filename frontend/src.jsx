import React,{useState,useEffect} from 'react';
import {createRoot} from 'react-dom/client';
function App(){
 const [items,setItems]=useState([]),[title,setTitle]=useState('');
 async function load(){setItems(await (await fetch('http://localhost:8000/api/todos')).json());}
 useEffect(()=>{load()},[]);
 async function add(e){e.preventDefault();await fetch('http://localhost:8000/api/todos',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title})});setTitle('');await load();}
 async function toggle(t){await fetch('http://localhost:8000/api/todos/'+t.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({completed:!t.completed})}); /* BUG: UI state not refreshed */}
 async function remove(t){await fetch('http://localhost:8000/api/todos/'+t.id,{method:'DELETE'});await load();}
 return <main><h1>Legacy ToDo</h1><form onSubmit={add}><input value={title} onChange={e=>setTitle(e.target.value)}/><button>추가</button></form>{items.map(t=><div key={t.id}><input type="checkbox" checked={t.completed} onChange={()=>toggle(t)}/>{t.title}<button onClick={()=>remove(t)}>삭제</button></div>)}</main>;
}
createRoot(document.getElementById('root')).render(<App/>);
