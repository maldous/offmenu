// A transient same-document return path. No URL, barcode, storage or data I/O.
export function setupCheckoutBrowse({$,getScope,setView,hasDialog,observe}){
  const items=[
    {view:'meals',open:$('checkout-browse-menu'),back:$('checkout-return-menu')},
    {view:'shelves',open:$('checkout-browse-pantry'),back:$('checkout-return-pantry'),heading:$('checkout-pantry-heading')},
  ];
  let ticket=null;
  const visible=view=>!$('workspace').hidden&&!$(view+'-page').hidden;
  const sameScope=(a,b)=>!!a&&!!b&&a.key===b.key&&a.identity===b.identity&&a.epoch===b.epoch&&a.session===b.session;
  const stillOwned=()=>ticket&&sameScope(getScope(),ticket.scope);
  function render(){
    if(ticket&&(!stillOwned()||!visible(ticket.item.view)))ticket=null;
    $('checkout-no-barcode').hidden=!getScope();
    for(const item of items)item.back.hidden=ticket?.item!==item;
  }
  for(const item of items){
    item.open.onclick=()=>{
      const scope=getScope();
      if(!scope||!visible('checkout')||hasDialog())return;
      ticket={scope,item};
      setView(item.view);
      render();
      if(stillOwned()&&visible(item.view)&&!hasDialog())item.heading?.focus();
    };
    item.back.onclick=()=>{
      if(!stillOwned()||ticket.item!==item||!visible(item.view)||hasDialog()){render();return;}
      const scope=ticket.scope;
      ticket=null;
      setView('checkout');
      render();
      if(sameScope(getScope(),scope)&&visible('checkout')&&!hasDialog())item.open.focus();
    };
  }
  observe(render);
  render();
}
