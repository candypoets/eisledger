export function createCompanyResearch({baseUrl=process.env.EISLEDGER_COMPANY_RESEARCH_URL??'http://company-research:8080',fetchImpl=fetch}={}){
 const root=new URL(baseUrl);
 if(!['http:','https:'].includes(root.protocol)||root.username||root.password||root.pathname!=='/')throw Error('Invalid company research service URL');
 const request=async path=>{
  const response=await fetchImpl(new URL(path,root),{signal:AbortSignal.timeout(10000),headers:{accept:'application/json'}});
  if(!response.ok)throw Error(`Company research service returned ${response.status}`);
  return response.json();
 };
 return {
  searchName:name=>request(`/v1/company-research/search?name=${encodeURIComponent(name)}&limit=10`),
  searchRcs:rcs=>request(`/v1/company-research/search?rcs=${encodeURIComponent(rcs)}&limit=10`),
  profile:rcs=>request(`/v1/company-research/companies/${encodeURIComponent(rcs)}`),
  filing:id=>request(`/v1/company-research/filings/${encodeURIComponent(id)}`),
 };
}
