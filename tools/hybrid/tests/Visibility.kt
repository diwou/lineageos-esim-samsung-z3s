fun main() {
    val internal = HybridState(1, mapOf(10 to 0,20 to 1),true)
    val tray = HybridState(2, mapOf(10 to 0,30 to 2),true)
    for (state in listOf(internal,tray)) {
        check(showZ3sProfile(true,false,10,state))
        check(showZ3sProfile(true,false,20,state) == (state.second==1))
        check(showZ3sProfile(true,false,30,state) == (state.second==2))
        check(showZ3sProfile(true,true,999,state))
        check(!showZ3sProfile(true,false,999,state))
        check(showZ3sProfile(false,false,999,state))
        check(showZ3sProfile(true,false,-1,state))
        check(showZ3sProfile(true,false,999,state.copy(known=false)))
    }
    check(showZ3sProfile(true,false,999,null))
    println("17 profile checks OK")
}
