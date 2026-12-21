import {test,assert} from 'orca/testing'
import {validate} from './worker'
test('only allow task and repository parameters',()=>{
  const entry='backend/api=refs/heads/main'
  assert.deepEqual(validate({name:'ud-12',entries:[entry]}),['ud-12',entry,'--backend','orca'])
  for(const spec of [{name:'-x',entries:[entry]},{name:'ud-12',entries:[entry,entry]},{name:'ud-12',entries:['../repo=refs/heads/main']}]){
    let failed=false
    try{validate(spec)}catch{failed=true}
    assert.equal(failed,true)
  }
})
