// 할 일 API 요청 계층. 화면 컴포넌트(src.jsx)는 todoApi만 사용한다.

// B12: API 주소를 한 곳에서 설정. 기본값은 기존 주소와 같다.
const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000';
const TODOS = '/api/todos';

export class ApiError extends Error {
 constructor(status, message){super(message);this.status=status;}
}

// B07: detail은 문자열(HTTPException) 또는 검증 오류 배열(Pydantic)이다 (D3).
function errorMessage(detail, status){
 if(typeof detail==='string') return detail;
 if(Array.isArray(detail)){const msg=detail.map(d=>d?.msg).filter(Boolean).join(', ');if(msg) return msg;}
 return `요청이 실패했습니다 (${status})`;
}

// B07: 응답 상태를 확인하고, 실패하면 ApiError를 던진다.
async function request(path, {method='GET', json}={}){
 let res;
 try{
  res=await fetch(API_BASE+path,json===undefined?{method}:{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(json)});
 }catch{
  throw new ApiError(0,'서버에 연결할 수 없습니다');
 }
 const data=await res.json().catch(()=>null);
 if(!res.ok) throw new ApiError(res.status,errorMessage(data?.detail,res.status));
 return data;
}

export const todoApi={
 list:()=>request(TODOS),
 create:(title)=>request(TODOS,{method:'POST',json:{title}}),
 update:(id,patch)=>request(`${TODOS}/${id}`,{method:'PATCH',json:patch}),
 remove:(id)=>request(`${TODOS}/${id}`,{method:'DELETE'}),
};
