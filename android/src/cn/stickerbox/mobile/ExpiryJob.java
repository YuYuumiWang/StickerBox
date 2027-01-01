package cn.stickerbox.mobile;

import android.app.job.JobService;
import android.app.job.JobParameters;

public final class ExpiryJob extends JobService {
    @Override public boolean onStartJob(JobParameters params){
        Box b=(Box)getApplication();
        b.io.execute(()->{
            boolean retry=false;
            try{b.db.purge();b.db.sweep();b.db.schedule();}
            catch(RuntimeException err){retry=true;}
            boolean again=retry;
            b.main.post(()->jobFinished(params,again));
        });
        return true;
    }
    @Override public boolean onStopJob(JobParameters params){return true;}
}
