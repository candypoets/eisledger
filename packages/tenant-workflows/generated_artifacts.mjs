import {mkdirSync,readFileSync,writeFileSync,existsSync,lstatSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {hash} from './accounting/mapping/packet.mjs';

function publish(workspace,path,bytes,sha256){
 let current=workspace;
 for(const part of path.split('/')){current=join(current,part);if(existsSync(current)&&lstatSync(current).isSymbolicLink())throw Error('Symlinked artifact destination');}
 const destination=join(workspace,path);mkdirSync(dirname(destination),{recursive:true});
 if(existsSync(destination)){if(hash(readFileSync(destination))!==sha256)throw Error('Immutable artifact conflict');}
 else writeFileSync(destination,bytes,{mode:0o600,flag:'wx',flush:true});
}

// Export cached native bytes. Never render a replacement for an Odoo artifact.
export async function exportPayrollArtifacts({rpc,result,workspace}){
 const cases=result.continuation?.finalInspection?.cases??result.continuation?.inspection?.cases??[];
 const artifacts=[];
 for(const c of cases){
  const pdf=c.payslip?.payslip_pdf;
  if(!pdf?.attachment_id||!pdf.digest_matches)continue;
  const row=(await rpc('ir.attachment','read',[[pdf.attachment_id],['datas','res_model','res_id','mimetype']],{context:{bin_size:false}}))[0];
  const bytes=Buffer.from(row?.datas??'','base64'),sha256=hash(bytes);
  if(row?.res_model!=='hr.payslip'||row.res_id!==c.payslip.id||row.mimetype!=='application/pdf'||sha256!==pdf.recorded_sha256||!bytes.subarray(0,5).equals(Buffer.from('%PDF-')))throw Error('Native payslip PDF integrity failure');
  const year=c.period?.from?.slice(0,4);if(!/^\d{4}$/.test(year??''))throw Error('Missing native payslip period');
  const path=`reports/payroll_social/${year}/${c.period.from.slice(0,7)}/payslip-${c.payslip.id}-${sha256}.pdf`;
  publish(workspace,path,bytes,sha256);
  artifacts.push({path,sha256,model:'hr.payslip',id:c.payslip.id,contentType:'application/pdf'});
  for(const declaration of c.payslip.declaration_artifacts??[]){
   if(declaration.state!=='prepared'||!declaration.artifact?.attachment_id)continue;
   const a=declaration.artifact;
   const row=(await rpc('ir.attachment','read',[[a.attachment_id],['datas','res_model','res_id','mimetype']],{context:{bin_size:false}}))[0];
   const bytes=Buffer.from(row?.datas??'','base64'),sha256=hash(bytes);
   const extensions={'text/plain':'txt','application/xml':'xml','application/pdf':'pdf','text/csv':'csv','application/json':'json'};
   if(row?.res_model!=='eisledger.lu.payroll.export'||row.res_id!==declaration.id||sha256!==a.sha256||row.mimetype!==a.mimetype||!extensions[a.mimetype])throw Error('Native payroll declaration integrity failure');
   const path=`reports/payroll_social/${year}/${c.period.from.slice(0,7)}/export-${declaration.id}-${sha256}.${extensions[a.mimetype]}`;
   publish(workspace,path,bytes,sha256);
   artifacts.push({path,sha256,model:'eisledger.lu.payroll.export',id:declaration.id,contentType:a.mimetype});
  }
 }
 return artifacts;
}
